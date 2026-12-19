"""Network-level synthetic planning; no external services or operational writes."""
import math
import networkx as nx
from services.params import modal_speeds, freight, carbon_factors


def route_options(lanes, origin, destination, weight=1.0, closed=()):
    """Search actual dataset lanes, including mode changes. Transfer costs/time are assumptions."""
    blocked = set(closed)
    if origin == destination or origin in blocked or destination in blocked:
        return []
    g = nx.DiGraph()
    modes = set(modal_speeds())
    for lane in lanes:
        o, d, mode = int(lane['o']), int(lane['d']), lane['mode']
        km = float(lane['distance_km'])
        if o in blocked or d in blocked or mode not in modes or not math.isfinite(km) or km <= 0:
            continue
        speed = modal_speeds()[mode]
        h = km / speed.mean_kmph + speed.handling_hours
        risk = lane.get('delay_risk')
        risk = float(risk) if risk is not None and math.isfinite(float(risk)) else None
        cost = km * weight * freight()[('freight_inr_per_tkm', mode)]
        co2 = km * weight * carbon_factors()[mode]
        entry = ('lane', lane['id'])
        g.add_edge((o, mode), entry, cost=cost, hours=h, carbon=co2, risk=(risk if risk is not None else .5)*h, lane={**lane, 'risk':risk,'cost':cost,'hours':h,'carbon':co2})
        g.add_edge(entry, (d, mode), cost=0, hours=0, carbon=0, risk=0)
    by_node = {}
    for n in list(g.nodes):
        if isinstance(n[0], int):
            by_node.setdefault(n[0], []).append(n)
    for node, states in by_node.items():
        for a in states:
            for b in states:
                if a != b:
                    g.add_edge(a, b, cost=250*weight, hours=3, carbon=0, risk=1.5, transfer=True)
    start, end = ('start', origin), ('end', destination)
    g.add_nodes_from([start, end])
    for n in by_node.get(origin, []):
        g.add_edge(start,n,cost=0,hours=0,carbon=0,risk=0)
    for n in by_node.get(destination, []):
        g.add_edge(n,end,cost=0,hours=0,carbon=0,risk=0)
    out = []
    for name, metric in [('Fastest','hours'),('Lowest cost','cost'),('Lowest carbon','carbon'),('Lower risk','risk'),('Balanced','balanced')]:
        def w(a,b,e):
            return e['hours']/24 + e['cost']/(1000*weight) + e['carbon']/(100*weight) + e['risk']/24 if metric == 'balanced' else e[metric] + 1e-8*e['hours']
        try:
            path = nx.shortest_path(g,start,end,weight=w)
        except nx.NetworkXNoPath:
            continue
        edges = [g[a][b] for a,b in zip(path,path[1:])]
        legs = [e['lane'] for e in edges if 'lane' in e]
        out.append({'name':name,'legs':legs,'distance_km':sum(x['distance_km'] for x in legs),'cost':sum(e['cost'] for e in edges),'hours':sum(e['hours'] for e in edges),'carbon':sum(e['carbon'] for e in edges),'risk_hours':sum(e['risk'] for e in edges),'transfers':sum(bool(e.get('transfer')) for e in edges),'unknown_risk_legs':sum(x['risk'] is None for x in legs)})
    return out


def simulate(suppliers, links, orders, seeds, days, severity, demand_pct=0):
    """Daily deterministic exposure through directed tier links. Strongest path is used,
    rather than adding overlapping dependencies. PO exposure is not a forecast of loss."""
    known = {int(s['id']):s for s in suppliers}
    seeds = set(map(int,seeds)) & known.keys()
    graph = {i:[] for i in known}
    for l in links:
        a,b = l['source'], l['target']
        if a in known and b in known:
            graph[a].append((b,max(0,min(1,float(l['share'])/100))))
    exp = {i:float(severity) for i in seeds}
    arrival = {i:1 for i in seeds}
    timeline = []
    for day in range(1,days+1):
        if day > 1:
            nxt = dict(exp)
            for a,impact in exp.items():
                for b,share in graph[a]:
                    propagated = impact*share
                    if propagated > nxt.get(b,0) and propagated >= .01:
                        nxt[b] = propagated
                        arrival.setdefault(b,day)
            exp = nxt
        exposure = sum(float(o['value'])*exp.get(o['supplier_id'],0)*(1+demand_pct/100) for o in orders)
        timeline.append({'day':day,'affected':len(exp),'exposure_inr':round(exposure,2)})
    total = sum(float(o['value']) for o in orders)*(1+demand_pct/100)
    qty = sum(float(o['qty'])*exp.get(o['supplier_id'],0)*(1+demand_pct/100) for o in orders)
    impacted = [{'id':i,'name':known[i]['name'],'tier':known[i]['tier'],'arrival_day':arrival[i],'exposure':round(v,4)} for i,v in sorted(exp.items(),key=lambda kv:-kv[1])]
    final = timeline[-1]['exposure_inr']
    return {'timeline':timeline,'suppliers':impacted,'exposed_units':round(qty,1),'open_order_value_inr':round(total,2),'exposure_inr':final,'exposed_share':round(final/total,4) if total else 0,'assumptions':'One day per tier link; strongest path, share-weighted disruption; open purchase order exposure, not realised loss or predicted service level.'}


def simulate_pack(pid, supplier_id, days, severity, demand_pct):
    from ml.data import q
    from services.business import records
    ss = records(q('select id,name,tier from suppliers where pack_id=:p',p=pid))
    if supplier_id not in {s['id'] for s in ss}:
        raise ValueError('Supplier is not in the active dataset')
    ll = records(q('select from_supplier_id source,to_supplier_id target,share_pct share from supplier_links where pack_id=:p',p=pid))
    oo = records(q('select supplier_id,sum(qty) qty,sum(qty*unit_price) value from orders where pack_id=:p and received_at is null group by supplier_id',p=pid))
    return simulate(ss,ll,oo,[supplier_id],days,severity,demand_pct)


def reallocation(pid, supplier_id, part_id, quantity, max_lead, max_risk, min_local, carbon_weight):
    """Read-only decision proposal excluding the disrupted supplier. Reserve open order
    quantity conservatively against each quoted monthly capacity, then reuse verified MILP.
    """
    from dataclasses import replace
    from ml.data import q
    from optimiser.sourcing import candidates, solve
    quotes = candidates(pid, part_id, quantity)
    source = next((c for c in quotes if c.supplier_id == supplier_id), None)
    if source is None:
        raise ValueError('Disrupted supplier has no quote for this part in the active dataset')
    commitments = q('''select supplier_id,coalesce(sum(qty),0) committed from orders
        where pack_id=:p and part_id=:i and received_at is null group by supplier_id''',p=pid,i=part_id)
    used = {int(r.supplier_id):float(r.committed) for r in commitments.itertuples()}
    eligible = [replace(c,cap=max(0,c.cap-used.get(c.supplier_id,0))) for c in quotes if c.supplier_id != supplier_id]
    result = solve(eligible,quantity,max_lead=max_lead,max_failure=max_risk,loc_min=min_local/100,carbon_weight=carbon_weight)
    result['baseline_quote_inr'] = source.price*quantity
    result['assumptions'] = 'Proposal only. All open orders reserve monthly quote capacity (conservative); verify actual spare capacity, quality, lead times and supplier acceptance. No order is changed.'
    if result['status']=='optimal':
        result['alternate_quote_inr'] = sum(a['qty']*a['price'] for a in result['allocation'])
        result['quote_delta_inr'] = result['alternate_quote_inr']-result['baseline_quote_inr']
    return result
