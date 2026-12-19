"""Seeded stochastic pack generator.  python -m simulator.generate --company daimler --seed 42 --size small [--load]
Same seed => identical files (manifest.json carries sha256 of each).  Labels are written ONLY to labels/*.csv."""
from __future__ import annotations
import argparse, json, math, shutil, sys
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from config import get_settings, ROOT
from simulator.common import haversine_km, jitter_latlon, ou_series, sha256_file, in_india

GENERATOR_VERSION = "1.0.0"
HERE = Path(__file__).parent
PREFIX = ["Apex", "Vega", "Kaveri", "Sundar", "Nila", "Orion", "Tara", "Meru", "Indus", "Surya", "Anand", "Vikram", "Pragati", "Shakti", "Navin", "Ganga", "Aarav", "Lotus", "Mahi", "Sahyadri", "Deccan", "Cauvery", "Narmada", "Zenith"]
SUFFIX = ["Components", "Engineering", "Industries", "Precision", "Dynamics", "Systems", "Works", "Technologies", "Manufacturing", "Alloys", "Polymers", "Controls", "Fabricators", "Forge", "Electricals"]
LEGAL = ["Pvt Ltd", "Ltd", "LLP", "Private Limited"]
CERTS = ["ISO9001", "IATF16949", "ISO14001", "ISO45001", "NABL", "CE", "RoHS", "AS9100"]
PRONE = {"machined", "fasteners", "electronics", "semiconductors", "passives", "pcb", "sensors", "memory", "storage_media", "networking", "servers", "breaker_parts", "bushings", "spares", "connectors"}
MRO_TYPES = {"commercial_vehicles": ["CNC machining centre", "Hydraulic press", "Paint-shop pump", "Forklift", "Welding robot"],
             "grid_equipment": ["Winding machine", "Vapour-phase dryer", "Test-bay transformer", "Overhead crane", "Vacuum oil plant"],
             "auto_components_electronics": ["SMT line", "Reflow oven", "CNC grinder", "Test bench", "Injection moulding press"],
             "heavy_engineering_defence": ["Plate rolling machine", "Vertical turning lathe", "Overhead crane", "Welding station", "Heat-treatment furnace"],
             "it_hardware_procurement": ["CRAC cooling unit", "UPS bank", "Diesel genset", "Core switch", "Rack PDU"]}


def load_cfg(company: str) -> dict:
    f = HERE / "companies" / f"{company}.yaml"
    if not f.exists():
        raise SystemExit(f"unknown company '{company}' (available: {[p.stem for p in (HERE/'companies').glob('[a-z]*.yaml')]})")
    return yaml.safe_load(f.read_text())


def _j(x) -> str:
    return json.dumps(x, sort_keys=True, separators=(",", ":"))


class Gen:
    def __init__(self, company: str, seed: int, size: str):
        self.cfg = load_cfg(company)
        if size not in self.cfg["sizes"]:
            raise SystemExit(f"size must be one of {list(self.cfg['sizes'])}")
        self.company, self.seed, self.size = company, seed, size
        self.sz = self.cfg["sizes"][size]
        self.rng = np.random.default_rng(seed)
        self.as_of = pd.Timestamp(self.cfg["as_of"])
        self.days = int(365 * self.sz["years"])
        self.start = self.as_of - pd.Timedelta(days=self.days)
        self.weeks = self.days // 7 + 1
        self.T: dict[str, pd.DataFrame] = {}
        self.L: list[dict] = []  # labels

    def label(self, kind, etype, eid, ts=None, **detail):
        self.L.append(dict(kind=kind, entity_type=etype, entity_id=int(eid), ts=(pd.Timestamp(ts).isoformat() if ts is not None else ""), detail=_j(detail)))

    def wk(self, ts) -> int:
        return int(min(max((pd.Timestamp(ts) - self.start).days // 7, 0), self.weeks - 1))

    # ------------------------------------------------------------------ locations
    def locations(self):
        r, cfg = self.rng, self.cfg
        seeds = pd.read_csv(ROOT / "data" / "seeds" / "locations.csv")
        rows = pd.concat([seeds[seeds.company.isin(cfg["seed_companies"])], seeds[seeds.company == "Shared logistics"]])
        loc = [dict(code=x.id, type=x.type, name=x.name, city=x.city, state=x.state, lat=float(x.lat), lon=float(x.lon), precision=x.precision, confidence=x.confidence, synthetic=False, editable=True, capacity=np.nan) for x in rows.itertuples()]
        for c in yaml.safe_load((HERE / "companies" / "_clusters.yaml").read_text()):
            loc.append(dict(code=c["code"], type="cluster", name=c["name"], city=c["city"], state=c["state"], lat=c["lat"], lon=c["lon"], precision="approx", confidence="low", synthetic=True, editable=True, capacity=np.nan))
        df = pd.DataFrame(loc)
        self.demand_sites = df[df.type.isin(cfg["demand_site_types"]) & df.code.isin(rows.id)].reset_index(drop=True)
        if self.demand_sites.empty:
            raise SystemExit("no demand sites in seeds for this company")
        self.clusters = df[df.type == "cluster"].set_index("code")
        self.ports = df[df.code.isin(cfg["ports"])].reset_index(drop=True)
        self.loc_rows = loc
        n = len(df)

        def add(type_, name, lat, lon, city, state, cap=np.nan):
            self.loc_rows.append(dict(code=f"GEN-{type_[:3].upper()}{len(self.loc_rows):04d}", type=type_, name=name, city=city, state=state, lat=round(lat, 5), lon=round(lon, 5), precision="synthetic", confidence="low", synthetic=True, editable=True, capacity=cap))
            return len(self.loc_rows)  # 1-based id

        self.add_loc = add
        anchors = pd.concat([self.demand_sites[["lat", "lon", "city", "state"]], self.ports[["lat", "lon", "city", "state"]].iloc[:2]]).reset_index(drop=True)
        self.wh_ids, self.mro_ids = [], []
        for i in range(self.sz["warehouses"]):
            a = anchors.iloc[int(r.integers(len(anchors)))]
            la, lo = jitter_latlon(r, a.lat, a.lon, 40)
            dark = r.random() < 0.25
            self.wh_ids.append(add("dark_wh" if dark else "warehouse", f"{'Dark warehouse' if dark else 'Warehouse'} {i+1} near {a.city} (illustrative)", la, lo, a.city, a.state, cap=float(r.integers(2000, 20000))))
        for i in range(self.sz["mro_depots"]):
            a = self.demand_sites.iloc[i % len(self.demand_sites)]
            la, lo = jitter_latlon(r, a.lat, a.lon, 25)
            self.mro_ids.append(add("mro_depot", f"MRO depot {i+1} near {a.city} (illustrative)", la, lo, a.city, a.state))

    def loc_id(self, code: str) -> int:
        for i, x in enumerate(self.loc_rows):
            if x["code"] == code:
                return i + 1
        raise KeyError(code)

    # ------------------------------------------------------------------ commodities
    def commodities(self):
        r = self.rng
        series, self.cidx = [], {}
        for k, c in self.cfg["commodities"].items():
            lvl = ou_series(r, self.weeks, c["start"], c["theta"], c["sigma"], c["jump_p"], c["jump"])
            self.cidx[k] = lvl
        spike_key = "steel" if "steel" in self.cidx else next(iter(self.cidx))
        w0 = int(self.weeks * r.uniform(0.35, 0.7))
        decay = np.exp(-np.arange(self.weeks - w0) / 8.0)
        self.cidx[spike_key][w0:] *= 1 + 0.2 * decay
        self.label("steel_spike", "commodity", 0, self.start + pd.Timedelta(weeks=w0), key=spike_key, magnitude=0.2)
        for k, lvl in self.cidx.items():
            for w in range(self.weeks):
                series.append(dict(key=k, date=(self.start + pd.Timedelta(weeks=w)).date().isoformat(), value=round(float(lvl[w]), 3), unit=self.cfg["commodities"][k]["unit"], source="simulated (OU+jumps; replaced by World Bank Pink Sheet when ingested)"))
        self.T["commodity_series"] = pd.DataFrame(series)
        self.spike = (spike_key, w0)

    # ------------------------------------------------------------------ parts + bom
    def parts(self):
        r, cfg = self.rng, self.cfg
        cats = cfg["categories"]
        names = [c["name"] for c in cats]
        share = np.array([c["share"] for c in cats]); share /= share.sum()
        n = self.sz["parts"]
        n0 = len(cfg["products"])
        rest = n - n0
        lv_counts = [n0] + [int(rest * f) for f in (0.10, 0.25, 0.40)]
        lv_counts.append(n - sum(lv_counts))
        self.p_level = np.concatenate([[k] * c for k, c in enumerate(lv_counts)])
        comm_keys = list(cfg["commodities"])
        rows = []
        self.p_cat = []
        for i in range(n):
            lvl = int(self.p_level[i])
            if lvl == 0:
                c = next(x for x in cats if x["name"] == "assemblies") if "assemblies" in names else cats[0]
                nm, cat, price, ck, crit, hs = cfg["products"][i], "finished_product", c["base_price"] * 40, c["commodity"], 0.95, "8704"
                make = "make"
            elif lvl == 4:
                ck = comm_keys[int(r.integers(len(comm_keys)))]
                u = cfg["commodities"][ck]
                price = (u["start"] / 1000 if "t" in u["unit"] else u["start"] / 200) * r.lognormal(0, .25)
                nm, cat, crit, hs, make = f"Raw material {ck} grade {chr(65 + i % 6)}{i}", "raw_material", float(r.beta(2, 6)), "7208", "buy"
            else:
                c = cats[int(r.choice(len(cats), p=share))]
                ck, cat, hs = c["commodity"], c["name"], c["hs"]
                nm = f"{c['nouns'][int(r.integers(len(c['nouns'])))]} {chr(65 + i % 26)}{i:04d}"
                price = c["base_price"] * r.lognormal(0, c["sigma"] * 0.6)
                crit = float(np.clip(r.beta(c["crit"] * 6 + .5, (1 - c["crit"]) * 6 + .5), .02, .99)); make = "buy"
            rows.append(dict(id=i + 1, sku=f"{cfg['name'][:3].upper()}-{(cat[:3] if lvl else 'FIN').upper()}-{i+1:05d}", name=nm, category=cat, hs_code=hs, criticality=round(crit, 3), commodity_key=ck, make_buy=make, unit="kg" if cat == "raw_material" else "ea", unit_cost=round(float(price), 2), level=lvl))
            self.p_cat.append(cat)
        # monthly volume (planner-known average), lognormal
        vol = r.lognormal(5.0, 1.0, n).round() + 5
        for i, row in enumerate(rows):
            row["monthly_volume"] = float(vol[i] * (5 if row["category"] == "raw_material" else 1))
        P = pd.DataFrame(rows)
        # BOM tree: children from next level, preferential attachment
        bom = []
        lvl_idx = {k: P.index[P.level == k].to_numpy() for k in range(5)}
        popularity = r.pareto(1.8, n) + 1
        for k in range(4):
            parents, kids = lvl_idx[k], lvl_idx[k + 1]
            if len(parents) == 0 or len(kids) == 0:
                continue
            w = popularity[kids] / popularity[kids].sum()
            covered = set()
            for p in parents:
                m = int(np.clip(r.poisson(4), 2, 8)); m = min(m, len(kids))
                ch = r.choice(kids, size=m, replace=False, p=w)
                for c in ch:
                    bom.append((p + 1, c + 1, float(np.round(r.lognormal(0.3, 0.6), 2)))); covered.add(c)
            for c in set(kids) - covered:  # orphans get a parent
                bom.append((int(parents[int(r.integers(len(parents)))]) + 1, c + 1, 1.0))
        self.T["bom"] = pd.DataFrame(bom, columns=["parent_part_id", "child_part_id", "qty"]).drop_duplicates(["parent_part_id", "child_part_id"]).reset_index(drop=True)
        self.T["bom"].insert(0, "id", range(1, len(self.T["bom"]) + 1))
        self.P = P

    # ------------------------------------------------------------------ suppliers
    def suppliers(self):
        r, cfg = self.rng, self.cfg
        cats = cfg["categories"]; cname = [c["name"] for c in cats]
        n = self.sz["suppliers"]
        n1, n2 = int(n * .38), int(n * .37)
        tiers = np.array([1] * n1 + [2] * n2 + [3] * (n - n1 - n2))
        share = np.array([c["share"] for c in cats]); share /= share.sum()
        used = set(); rows = []; self.s_loc = []
        counterfeit = set()
        prone_idx = [i for i in range(n) if tiers[i] <= 2]
        cat_of = []
        for i in range(n):
            if tiers[i] == 3:
                cat_of.append("raw_material" if r.random() < 0.75 else cname[int(r.choice(len(cats), p=share))])
            else:
                cat_of.append(cname[int(r.choice(len(cats), p=share))])
        elig = [i for i in prone_idx if cat_of[i] in PRONE]
        for i in elig:
            if r.random() < cfg["counterfeit_rate"] * 3:
                counterfeit.add(i)
        want = max(2, round(0.03 * len(prone_idx)))
        while len(counterfeit) < min(want, len(elig)):
            counterfeit.add(int(elig[int(r.integers(len(elig)))]))
        n_imp = int(n1 * cfg["import_share"])
        importers = set(r.choice(np.where(tiers == 1)[0], size=n_imp, replace=False).tolist()) if n_imp else set()
        self.hub = r.pareto(1.5, n) + 1
        raw_hubs = [c for c in ["LOC103", "LOC104", "LOC105", "LOC106", "LOC107", "XC07"] if c in self.clusters.index]
        for i in range(n):
            while True:
                nm = f"{PREFIX[int(r.integers(len(PREFIX)))]} {SUFFIX[int(r.integers(len(SUFFIX)))]} {LEGAL[int(r.integers(len(LEGAL)))]}"
                if nm not in used:
                    used.add(nm); break
                nm = f"{nm} {i}"; used.add(nm); break
            cat = cat_of[i]
            if i in importers:
                p = self.ports.iloc[int(r.integers(len(self.ports)))]
                lid = self.add_loc("supplier_site", f"{nm} - import agent site, {p.city} (synthetic)", p.lat + r.normal(0, .02), p.lon + r.normal(0, .02), p.city, p.state)
            else:
                if cat == "raw_material":
                    code = raw_hubs[int(r.integers(len(raw_hubs)))]
                else:
                    c = next(x for x in cats if x["name"] == cat)
                    cw = {k: v for k, v in c["clusters"].items() if v > 0 and k in self.clusters.index}
                    code = r.choice(list(cw), p=np.array(list(cw.values())) / sum(cw.values()))
                hub = self.clusters.loc[code]
                la, lo = jitter_latlon(r, hub.lat, hub.lon, 30)
                typ = "origin" if (tiers[i] == 3 and r.random() < .35) else "supplier_site"
                lid = self.add_loc(typ, f"{nm} site, {hub.city} (synthetic)", la, lo, hub.city, hub.state)
            cf = i in counterfeit
            ncert = int(np.clip(r.poisson(.6 if cf else 3.0), 0, len(CERTS)))
            certs = sorted(r.choice(CERTS, size=ncert, replace=False).tolist()) if ncert else []
            caps = sorted({cat, *[cname[int(j)] for j in r.integers(len(cname), size=int(r.integers(0, 3)))]}) if cat != "raw_material" else ["raw_material"]
            rows.append(dict(id=i + 1, name=nm, tier=int(tiers[i]), location_id=lid, category=cat, capabilities=_j(caps), certs=_j(certs),
                             indigenous_pct=round(float(100 * r.beta(1, 7) if i in importers else 100 * r.beta(5, 2)), 1),
                             financial_proxy=round(float(r.beta(3, 3) if cf else r.beta(5, 2)), 3),
                             broker_flag=bool(r.random() < (.65 if cf else cfg["broker_rate"])), is_importer=i in importers))
            self.s_loc.append(lid)
            if cf:
                self.label("counterfeit_supplier", "supplier", i + 1, None)
        S = pd.DataFrame(rows)
        self.counterfeit = {i + 1 for i in counterfeit}
        # latent supplier parameters (never written to feature files)
        self.s_rel = r.beta(8, 2, n)
        self.s_q = r.beta(2, 80, n)
        # quality drops & failures
        self.s_drop, self.s_fail = {}, {}
        for i in range(n):
            if tiers[i] == 1 and r.random() < .08:
                t0 = self.start + pd.Timedelta(days=int(r.integers(60, max(self.days - 60, 61))))
                self.s_drop[i] = (t0, t0 + pd.Timedelta(days=int(r.integers(45, 90))))
                self.label("supplier_quality_drop", "supplier", i + 1, t0)
        for i in range(n):
            if tiers[i] != 1:
                continue
            pf = float(np.clip(.08 + .55 * (1 - S.financial_proxy[i]) ** 2 + (.2 if i in self.s_drop else 0), 0, .7))
            if r.random() < pf and self.days > 200:
                t = self.start + pd.Timedelta(days=int(r.integers(120, self.days)))
                self.s_fail[i] = t
                self.label("supplier_failure", "supplier", i + 1, t)
        # links tier k+1 -> tier k (broker hop for counterfeit suppliers)
        links = []
        by_tier = {k: S.index[S.tier == k].to_numpy() for k in (1, 2, 3)}
        for k in (1, 2):
            for up in by_tier[k]:
                if len(by_tier[k + 1]) == 0:
                    continue
                cand = by_tier[k + 1]
                same = cand[S.category.to_numpy()[cand] == S.category[up]]
                pool = same if len(same) >= 2 else cand
                for d in r.choice(pool, size=min(len(pool), int(r.integers(1, 4))), replace=False):
                    links.append((int(d) + 1, int(up) + 1, S.category[up], round(float(r.uniform(10, 100)), 1)))
        brokers = np.where(S.broker_flag.to_numpy() & (tiers == 2))[0]
        for cf in counterfeit:
            if len(brokers) and r.random() < .6:
                b = int(brokers[int(r.integers(len(brokers)))])
                links.append((b + 1, cf + 1, S.category[cf], 100.0))
        L = pd.DataFrame(links, columns=["from_supplier_id", "to_supplier_id", "part_family", "share_pct"]).drop_duplicates(["from_supplier_id", "to_supplier_id"]).reset_index(drop=True)
        L.insert(0, "id", range(1, len(L) + 1))
        self.T["supplier_links"] = L
        self.S = S

    # ------------------------------------------------------------------ supplier_parts
    def supplier_parts(self):
        r, cfg = self.rng, self.cfg
        P, S = self.P, self.S
        cats = {c["name"]: c for c in cfg["categories"]}
        p_single = {k: float(r.beta(*c["single"])) for k, c in cats.items()}
        sites = self.demand_sites
        self.home_plant = r.choice(len(sites), size=len(P), p=np.array([2.0 if i == 0 else 1.0 for i in range(len(sites))]) / (len(sites) + 1.0))
        slat = np.array([self.loc_rows[l - 1]["lat"] for l in S.location_id]); slon = np.array([self.loc_rows[l - 1]["lon"] for l in S.location_id])
        rows = []
        endidx = {k: v[-1] / v[0] for k, v in self.cidx.items()}
        for i, p in P.iterrows():
            if p.level == 0:
                continue
            tier_pool = S.index[S.tier == (1 if p.level <= 3 else r.choice([2, 3]))].to_numpy()
            if len(tier_pool) == 0:
                tier_pool = S.index.to_numpy()
            cap = np.array([p.category in json.loads(S.capabilities[j]) for j in tier_pool])
            pool = tier_pool[cap] if cap.sum() >= 2 else tier_pool
            plant = sites.iloc[self.home_plant[i]]
            d = haversine_km(plant.lat, plant.lon, slat[pool], slon[pool])
            w = self.hub[pool] * np.exp(-d / 800.0); w = w / w.sum()
            single = r.random() < p_single.get(p.category, .4)
            k = 1 if single else int(r.integers(2, 4))
            ch = r.choice(pool, size=min(k, len(pool)), replace=False, p=w) if len(pool) > 1 else pool[:1]
            beta = cats[p.category]["beta"] if p.category in cats else 0.9
            for rank, j in enumerate(ch):
                s = S.iloc[j]
                disc = float(r.uniform(.72, .9)) if (j + 1) in self.counterfeit else 1.0
                contract = str(r.choice(["fixed", "indexed", "spot"], p=[.3, .4, .3]))
                price = p.unit_cost * (1 + beta * (endidx.get(p.commodity_key, 1) - 1)) * float(r.lognormal(0, .08)) * {"fixed": 1.03, "indexed": 1.0, "spot": .98}[contract] * disc
                dist = float(haversine_km(plant.lat, plant.lon, slat[j], slon[j]))
                lt = cats[p.category]["lead"] if p.category in cats else 20
                lt = lt * float(r.lognormal(0, .25)) + dist / 600 + (20 if s.is_importer else 0)
                mv = p.monthly_volume
                rows.append(dict(supplier_id=int(j) + 1, part_id=int(i) + 1, price=round(float(price), 2), moq=int(r.choice([1, 10, 50, 100, 500], p=[.3, .25, .2, .15, .1])) if p.unit_cost < 5000 else 1,
                                 lead_time_days=round(lt, 1), capacity_per_month=round(float(mv * r.uniform(1.3, 4.0) / (1 if single else 1.5)), 1), contract_type=contract,
                                 localised_pct=round(float(np.clip(s.indigenous_pct + r.normal(0, 8), 0, 100)), 1), is_primary=rank == 0, base_price=round(float(p.unit_cost), 2), beta=beta))
        SP = pd.DataFrame(rows)
        SP.insert(0, "id", range(1, len(SP) + 1))
        self.SP = SP

    # ------------------------------------------------------------------ price history (weekly) arrays
    def price_arrays(self):
        beta_lag = {"fixed": 26, "indexed": 4, "spot": 0}
        out = np.zeros((len(self.SP), self.weeks))
        r = self.rng
        P = self.P.set_index("id")
        for k, sp in enumerate(self.SP.itertuples()):
            lvl = self.cidx[P.commodity_key[sp.part_id]]
            rel = lvl / lvl[0]
            lag = beta_lag[sp.contract_type]
            if sp.contract_type == "fixed":
                idx = np.repeat(rel[::26][: (self.weeks // 26) + 2], 26)[: self.weeks]
            elif lag:
                idx = np.concatenate([np.full(lag, rel[0]), rel[:-lag]])[: self.weeks]
            else:
                idx = rel
            nominal = sp.base_price * (1 + sp.beta * (idx - 1))
            ratio = sp.price / (sp.base_price * (1 + sp.beta * (rel[-1] - 1)) + 1e-9)
            out[k] = nominal * ratio * (1 + r.normal(0, .01, self.weeks))
        self.price_w = out
        return out

    # ------------------------------------------------------------------ lanes
    def lanes(self):
        r = self.rng
        P, SP, S, sites = self.P, self.SP, self.S, self.demand_sites
        lane_key, lanes = {}, []
        def lane(o_id, d_id, importer, cat):
            key = (o_id, d_id)
            if key in lane_key:
                return lane_key[key]
            a, b = self.loc_rows[o_id - 1], self.loc_rows[d_id - 1]
            dkm = float(haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])) * 1.28 * float(r.lognormal(0, .05))
            mode = "road"
            if importer:
                mode = "sea"; dkm += float(r.uniform(2500, 9000))
            elif dkm > 700 and r.random() < .35:
                mode = "rail"
            elif dkm > 1000 and cat in PRONE and r.random() < .12:
                mode = "air"
            lanes.append(dict(id=len(lanes) + 1, origin_loc_id=o_id, dest_loc_id=d_id, mode=mode, distance_km=round(dkm, 1),
                              route_polyline=_j([[a["lat"], a["lon"]], [b["lat"], b["lon"]]]), route_source="haversine-approx"))
            lane_key[key] = len(lanes)
            return len(lanes)
        sp_lane = []
        site_ids = [self.loc_id(c) for c in sites.code]
        for sp in SP.itertuples():
            s = S.iloc[sp.supplier_id - 1]
            if s.tier == 1:
                sp_lane.append(lane(int(s.location_id), site_ids[self.home_plant[sp.part_id - 1]], bool(s.is_importer), s.category))
            else:
                sp_lane.append(0)
        for w in self.wh_ids:
            lane(site_ids[int(r.integers(len(site_ids)))], w, False, "")
        self.SP["lane_id"] = pd.array([x or None for x in sp_lane], dtype="Int64")
        self.T["lanes"] = pd.DataFrame(lanes)
        self.site_ids = site_ids
        self.lane_df = self.T["lanes"].set_index("id")

    # ------------------------------------------------------------------ environment processes
    def environment(self):
        r, W = self.rng, self.weeks
        self.region_w: dict = {}
        self.port_c: dict = {}
        for _, p in self.ports.iterrows():
            a = np.zeros(W)
            for t in range(1, W):
                a[t] = np.clip(.85 * a[t - 1] + .15 * r.beta(2, 5) * 1.3 + r.normal(0, .03), 0, 1)
            self.port_c[p.code] = a
        # port shutdowns, floods
        events = []
        self.shut = []
        for _ in range(max(2, int(self.sz["years"] * 1.2))):
            p = self.ports.iloc[int(r.integers(len(self.ports)))]
            t0 = self.start + pd.Timedelta(days=int(r.integers(30, max(self.days - 20, 31)))); dur = int(r.integers(5, 15))
            self.shut.append((p.code, t0, t0 + pd.Timedelta(days=dur)))
            self.label("port_shutdown", "port", self.loc_id(p.code), t0, days=dur)
            events.append(dict(kind="port", location_id=self.loc_id(p.code), lat=p.lat, lon=p.lon, severity=1.0, tone=-6.0, text=f"Operations suspended at {p.name}", ts=t0.isoformat()))
        self.floods = []
        for _ in range(max(2, int(self.sz["years"] * 1.5))):
            c = self.clusters.iloc[int(r.integers(len(self.clusters)))]
            yr = int(r.integers(0, int(self.sz["years"]) + 1)); m = int(r.choice([7, 8, 9, 10, 11]))
            t0 = pd.Timestamp(year=(self.as_of - pd.Timedelta(days=365 * yr)).year, month=m, day=int(r.integers(1, 25)))
            if not (self.start <= t0 <= self.as_of - pd.Timedelta(days=10)):
                t0 = self.start + pd.Timedelta(days=int(r.integers(40, max(self.days - 20, 41))))
            dur = int(r.integers(4, 12))
            self.floods.append((c.lat, c.lon, 120.0, t0, t0 + pd.Timedelta(days=dur)))
            self.label("flood_closure", "area", 0, t0, lat=c.lat, lon=c.lon, days=dur)
            events.append(dict(kind="weather", location_id=None, lat=c.lat, lon=c.lon, severity=.9, tone=-5.0, text=f"Flooding closes roads near {c.city}", ts=t0.isoformat()))
        self.hist_events = events

    def weather(self, lat, lon, ts):
        key = (int(lat // 3), int(lon // 3))
        if key not in self.region_w:
            a = np.zeros(self.weeks)
            for t in range(1, self.weeks):
                a[t] = .7 * a[t - 1] + self.rng.normal(0, .12)
            self.region_w[key] = a
        d = pd.Timestamp(ts); m = d.month
        base = .12 + .55 * math.exp(-((m - 8) / 1.6) ** 2) + (.25 * math.exp(-((m - 11) / 1.0) ** 2) if (lon > 77 and lat < 14.5) else 0)
        v = base + self.region_w[key][self.wk(d)]
        for fl, fo, rad, a, b in self.floods:
            if a <= d <= b and haversine_km(lat, lon, fl, fo) < rad:
                v = max(v, .95)
        return float(np.clip(v, 0, 1))

    # ------------------------------------------------------------------ demand, orders, inventory
    def flows(self):
        r, P, SP, S = self.rng, self.P, self.SP, self.S
        days = pd.date_range(self.start, self.as_of, freq="D")
        nd = len(days)
        buy = P.index[(P.level >= 1) & (P.level <= 3)].to_numpy()
        n_tr = min(self.sz["tracked"], len(buy))
        w = P.criticality.to_numpy()[buy] + .2
        tracked = r.choice(buy, size=n_tr, replace=False, p=w / w.sum())
        tracked_set = set(int(t) for t in tracked)
        has_sp = SP.groupby("part_id").indices
        dem_rows, ord_rows, led_rows, snap_rows = [], [], [], []
        sudden = set(r.choice(tracked, size=max(3, int(n_tr * .10)), replace=False).tolist())
        ghost = set(r.choice(tracked, size=max(1, int(n_tr * .03)), replace=False).tolist())
        dup = set(r.choice(tracked, size=max(1, int(n_tr * .02)), replace=False).tolist())
        phantom = set(r.choice(tracked, size=max(2, int(n_tr * .04)), replace=False).tolist())
        phantom_type = {p: ("unbooked" if r.random() < .5 else "shrink") for p in phantom}
        medq = {}
        oid = 0
        dow = np.array([1.05, 1.1, 1.1, 1.1, 1.05, .35, .15])
        wkday = dow[days.dayofweek.to_numpy()]
        doy = days.dayofyear.to_numpy() / 365.25 * 2 * math.pi
        project = bool(self.cfg.get("project_demand"))
        part_order_idx = {}
        for pi in sorted(P.index[(P.level >= 1) & (P.level <= 3)]):
            pid = int(pi) + 1
            sps = has_sp.get(pid)
            if sps is None:
                continue
            sps = list(sps)
            lam = P.monthly_volume[pi] / 30.0
            plant_id = self.site_ids[self.home_plant[pi]]
            tr = int(pi) in tracked_set
            if tr:
                amp = r.uniform(.05, .25); ph = r.uniform(0, 6.28); g = r.normal(.1, .15) / nd
                base = lam * (1 + amp * np.sin(doy + ph)) * (1 + g * np.arange(nd)) * wkday / dow.mean()
                if project:
                    for _ in range(int(r.integers(3, 7)) * max(1, int(self.sz["years"]))):
                        s0 = int(r.integers(0, nd - 30)); base[s0:s0 + int(r.integers(10, 31))] *= r.uniform(1.5, 3.0)
                noise = r.lognormal(0, .25, nd)
                demand = np.maximum(0, np.round(r.poisson(np.maximum(base * noise, .01)) if lam < 30 else base * noise))
                orderq = np.maximum(0, np.round(demand * r.lognormal(0, .12, nd)))
                if int(pi) in sudden:
                    s0 = int(r.integers(nd // 2, nd - 20)); f = r.uniform(2.5, 4.0)
                    demand[s0:s0 + 14] = np.round(demand[s0:s0 + 14] * f); orderq[s0:s0 + 14] = np.round(orderq[s0:s0 + 14] * f)
                    self.label("sudden_demand", "part", pid, days[s0], factor=round(float(f), 2))
                if int(pi) in ghost:
                    s0 = int(r.integers(nd // 3, nd - 45)); L = int(r.integers(20, 40)); f = r.uniform(1.8, 3.0)
                    orderq[s0:s0 + L] = np.round(orderq[s0:s0 + L] * f)
                    self.label("ghost_demand", "part", pid, days[s0], factor=round(float(f), 2), days=L)
                dem_rows.append(pd.DataFrame(dict(part_id=pid, plant_id=plant_id, date=days.strftime("%Y-%m-%d"), demand_qty=demand, order_qty=orderq)))
            # --- orders
            period = int(r.choice([7, 14, 21, 30])) if tr else 45
            t = int(r.integers(0, period)) if tr else max(0, nd - 365 + int(r.integers(0, period)))
            probs = np.array([.7] + [.3 / max(len(sps) - 1, 1)] * (len(sps) - 1)); probs /= probs.sum()
            recv_by_day = np.zeros(nd)
            while t < nd - 1:
                sp = SP.iloc[int(r.choice(sps, p=probs))]
                s_i = int(sp.supplier_id) - 1
                dstart = days[t]
                qty = float(max(sp.moq, round(lam * period * r.lognormal(0, .12)))) if not tr else float(max(sp.moq, round(demand[t:t + period].sum() * r.lognormal(0, .06))))
                if qty <= 0:
                    t += period; continue
                price = float(self.price_w[int(sp.id) - 1, self.wk(dstart)])
                lane = self.lane_df.loc[int(sp.lane_id)] if sp.lane_id else None
                lt = sp.lead_time_days * float(r.lognormal(0, .1))
                loc = self.loc_rows[int(S.location_id[s_i]) - 1]
                wx = self.weather(loc["lat"], loc["lon"], dstart)
                imp = bool(S.is_importer[s_i])
                pc = 0.0
                if imp:
                    pc = float(self.port_c[min(self.port_c, key=lambda c: haversine_km(self.loc_rows[self.loc_id(c) - 1]['lat'], self.loc_rows[self.loc_id(c) - 1]['lon'], loc['lat'], loc['lon']))][self.wk(dstart)])
                    for pcode, a, b in self.shut:
                        if a <= dstart <= b + pd.Timedelta(days=lt / 2):
                            pc = max(pc, .98)
                dist = float(lane.distance_km) if lane is not None else 300.0
                mode = lane["mode"] if lane is not None else "road"
                ratio = qty / max(sp.capacity_per_month, 1)
                drop = s_i in self.s_drop and self.s_drop[s_i][0] <= dstart <= self.s_drop[s_i][1]
                fail_ramp = 0.0; fail_blk = 0.0; qpen = 0.0
                if s_i in self.s_fail:
                    dt = (self.s_fail[s_i] - dstart).days
                    if 0 < dt <= 120: fail_ramp = 14 * (1 - dt / 120); qpen = 6.0 * (1 - dt / 120)
                    elif -45 <= dt <= 0: fail_blk = 25.0; qpen = 3.5
                rel_pen = (1 - self.s_rel[s_i]) * 6
                delay = (r.normal(0, 1.2) - 3.0 + rel_pen + (6 if drop else 0) + fail_ramp + fail_blk + 2 * wx * (1 + dist / 800) * (0.5 if mode in ("rail", "air") else 1) + 6 * pc +
                         (0.7 if (mode == "road" and dstart.month in (6, 7, 8, 9)) else 0) + 1.5 * min(ratio, 2))
                delay = max(0.0, delay * float(r.lognormal(0, .2)))
                promised = dstart + pd.Timedelta(days=lt)
                recv = promised + pd.Timedelta(days=delay)
                rej = float(np.clip((self.s_q[s_i] + (.03 if drop else 0) + qpen / 100) * r.lognormal(0, .3) * 100, 0, 60))
                oid += 1
                status = "received" if recv <= self.as_of else ("late" if promised < self.as_of else "open")
                ord_rows.append((oid, pid, int(sp.supplier_id), plant_id, int(sp.lane_id) if sp.lane_id else None, qty, round(price, 2), dstart, promised, recv if status == "received" else None, status,
                                 round(delay, 2) if status == "received" else None, round(wx, 3), round(pc, 3), round(rej, 3) if status == "received" else None))
                if status == "received":
                    recv_by_day[min(max((recv - self.start).days, 0), nd - 1)] += qty
                if tr and int(pi) in dup and r.random() < .12:
                    oid += 1
                    ord_rows.append((oid, pid, int(sp.supplier_id), plant_id, int(sp.lane_id) if sp.lane_id else None, qty, round(price, 2), dstart + pd.Timedelta(days=int(r.integers(0, 2))), promised, None, "open", None, round(wx, 3), round(pc, 3), None))
                    self.label("duplicate_order", "order", oid, dstart)
                t += max(1, int(period * r.uniform(.85, 1.15)))
            if not tr:
                continue
            # --- inventory ledger (weekly aggregation) + snapshots
            wk_idx = np.arange(nd) // 7
            nw = wk_idx[-1] + 1
            W = lambda a: np.bincount(wk_idx, weights=a, minlength=nw)
            recv_w, dem_w = W(recv_by_day), W(demand)
            booked = dem_w * (1 + r.normal(0, .02, nw))
            ptype = phantom_type.get(int(pi))
            t0w = int(nw * r.uniform(.4, .75)) if ptype else nw + 1
            bal = lam * r.uniform(30, 60); phys = bal; unbooked_cum = 0.0
            cnt_every = int(r.integers(8, 14))
            for w_i in range(nw):
                ts = self.start + pd.Timedelta(weeks=int(w_i))
                issue = booked[w_i]; phys_issue = dem_w[w_i]
                if ptype == "unbooked" and w_i >= t0w:
                    issue = booked[w_i] * .05
                bal = bal + recv_w[w_i] - issue; phys = phys + recv_w[w_i] - phys_issue
                if ptype == "shrink" and w_i >= t0w and r.random() < .25:
                    phys -= lam * r.uniform(2, 6)
                if bal < 0:
                    led_rows.append((pid, plant_id, ts, "adjust", -bal, 0.0)); bal = 0.0
                if recv_w[w_i] > 0: led_rows.append((pid, plant_id, ts, "receipt", recv_w[w_i], bal + issue))
                if issue > 0: led_rows.append((pid, plant_id, ts, "issue", -issue, bal))
                if r.random() < .02:
                    a = float(r.normal(0, lam * .3)); bal = max(bal + a, 0); phys = max(phys + a, 0)
                    led_rows.append((pid, plant_id, ts, "adjust", a, bal))
                if w_i % cnt_every == (pid % cnt_every):
                    counted = max(0.0, phys + r.normal(0, lam * .05))
                    snap_rows.append((pid, plant_id, ts, round(bal, 2), round(counted, 2)))
                    led_rows.append((pid, plant_id, ts, "count", counted - bal if (ptype is None or w_i < t0w) else 0.0, bal))
                    if ptype is None or w_i < t0w:
                        bal = counted if abs(counted - bal) < lam * .2 else bal
            if ptype:
                self.label("phantom_stock", "part", pid, self.start + pd.Timedelta(weeks=t0w), phantom_kind=ptype)
        self.T["demand_history"] = pd.concat(dem_rows, ignore_index=True) if dem_rows else pd.DataFrame(columns=["part_id", "plant_id", "date", "demand_qty", "order_qty"])
        O = pd.DataFrame(ord_rows, columns=["id", "part_id", "supplier_id", "plant_id", "lane_id", "qty", "unit_price", "ordered_at", "promised_at", "received_at", "status", "delay_days", "weather_idx", "port_congestion", "reject_pct"])
        self.T["orders"] = O
        self.T["inventory_ledger"] = pd.DataFrame(led_rows, columns=["part_id", "location_id", "ts", "txn_type", "qty", "system_balance"]).round({"qty": 3, "system_balance": 3})
        self.T["inventory_snapshots"] = pd.DataFrame(snap_rows, columns=["part_id", "location_id", "ts", "system_qty", "counted_qty"])
        self.tracked = tracked_set
        # price history for tracked parts
        ph = []
        tp = self.SP[self.SP.part_id.isin({t + 1 for t in tracked_set})]
        dates = [(self.start + pd.Timedelta(weeks=w)).date().isoformat() for w in range(self.weeks)]
        for sp in tp.itertuples():
            row = self.price_w[sp.id - 1]
            ph.extend((sp.id, dates[w], round(float(row[w]), 3)) for w in range(self.weeks))
        self.T["price_history"] = pd.DataFrame(ph, columns=["supplier_part_id", "date", "price"])

    # ------------------------------------------------------------------ MRO
    def mro(self):
        r = self.rng
        n = {"small": 24, "medium": 90, "large": 260}[self.size]
        types = MRO_TYPES.get(self.cfg["sector"], MRO_TYPES["commercial_vehicles"])
        sites = [self.loc_id(c) for c in self.demand_sites.code]
        rows = []
        for i in range(n):
            wear = float(np.clip(r.gamma(2.0, 45), 0, 250)); torque = float(r.normal(40, 10)); rot = float(r.normal(1500, 180))
            air = float(r.normal(300, 2)); proc = air + 10 + float(r.normal(0, 1)); vib = float(np.clip(r.gamma(2, 1.1), .1, 12))
            age = int(r.integers(200, 4500))
            z = .015 * (wear - 90) + .04 * (torque - 40) + .25 * (vib - 2.2) + .0002 * (age - 2000)
            eta = 400 * math.exp(-z) * float(r.lognormal(0, .15))
            rul = float(r.weibull(2.2) * eta)
            rows.append(dict(id=i + 1, location_id=int(r.choice(sites)), name=f"{types[i % len(types)]} #{i+1}", type=types[i % len(types)], install_date=(self.as_of - pd.Timedelta(days=age)).date().isoformat(),
                             features=_j(dict(air_temp_k=round(air, 2), process_temp_k=round(proc, 2), rot_speed_rpm=round(rot, 1), torque_nm=round(torque, 2), tool_wear_min=round(wear, 1), vibration_mm_s=round(vib, 3), age_days=age))))
            self.label("mro_rul", "mro_asset", i + 1, self.as_of, rul_days=round(rul, 1))
        self.T["mro_assets"] = pd.DataFrame(rows)
        # spares stock
        P, SP = self.P, self.SP
        cand = SP.groupby("part_id").first().reset_index()
        cand = cand[cand.part_id.isin(P.id[(P.level >= 2) & (P.criticality > .4)])]
        rows = []
        for d in self.mro_ids:
            pick = cand.sample(n=min(len(cand), {"small": 15, "medium": 40, "large": 90}[self.size]), random_state=int(r.integers(1 << 30)))
            for sp in pick.itertuples():
                crit = float(P.criticality[sp.part_id - 1])
                rows.append(dict(part_id=int(sp.part_id), depot_id=d, qty=int(r.poisson(3)), min_qty=int(max(1, round(crit * 4))), criticality=round(crit, 3), lead_time_days=sp.lead_time_days, unit_cost=sp.price))
        M = pd.DataFrame(rows); M.insert(0, "id", range(1, len(M) + 1))
        self.T["mro_stock"] = M

    # ------------------------------------------------------------------ compliance, carbon, news, shipments
    def compliance(self):
        r, SP, S = self.rng, self.SP, self.S
        t1 = SP[SP.supplier_id.isin(S.id[S.tier == 1])]
        ev = np.array(["self-declared", "audited", "certificate"])
        pct = np.clip(t1.localised_pct.to_numpy() + r.normal(0, 6, len(t1)), 0, 100).round(1)
        cd = pd.DataFrame(dict(part_id=t1.part_id.to_numpy(), supplier_id=t1.supplier_id.to_numpy(), domestic_value_pct=pct, evidence=ev[r.integers(0, 3, len(t1))]))
        cd.insert(0, "id", range(1, len(cd) + 1)); self.T["content_declarations"] = cd
        rules = pd.read_csv(ROOT / "data" / "policy" / "compliance_rules.csv")
        keep = set(self.cfg["policy_schemes"]) | {"SOURCING"}
        self.T["compliance_rules"] = rules[rules.scheme.isin(keep)].reset_index(drop=True)
        self.T["carbon_factors"] = pd.read_csv(ROOT / "data" / "policy" / "carbon_factors.csv")

    def news(self):
        r = self.rng
        places = [(p.city, self.loc_id(p.code)) for p in self.ports.itertuples()] + [(c.city, None) for c in self.clusters.itertuples()]
        tpl_rel = ["Workers strike at {c} port, cargo handling delayed", "Heavy rain and flooding disrupt industrial belt near {c}", "Truckers protest blocks highways around {c}", "Fire at manufacturing unit in {c} halts supply", "Export curbs announced on key metals, prices jump", "Cyclone warning issued for coast near {c}", "Shipping lines divert vessels, container shortage at {c}"]
        tpl_irr = ["Local cricket team wins series in {c}", "Film festival opens in {c} this weekend", "New restaurant chain launches in {c}", "Tech start-up raises funding round in {c}", "Temple festival draws crowds in {c}", "University announces new campus near {c}"]
        rows, lab = [], []
        for i in range(int({"small": 120, "medium": 400, "large": 1200}[self.size])):
            rel = r.random() < .4
            c, lid = places[int(r.integers(len(places)))]
            txt = (tpl_rel if rel else tpl_irr)[int(r.integers(len(tpl_rel if rel else tpl_irr)))].format(c=c)
            tone = float(np.clip(r.normal(-4.0 if rel else 0.5, 2.0), -10, 10))
            ts = self.start + pd.Timedelta(hours=int(r.integers(0, self.days * 24)))
            rows.append(dict(kind="news", location_id=lid, lat=np.nan, lon=np.nan, severity=0.0, tone=round(tone, 2), text=txt, ts=ts.isoformat()))
            lab.append((i + 1, rel, float(np.clip(abs(tone) / 10 + r.normal(0, .1), 0, 1)) if rel else 0.0))
        ev = pd.DataFrame(self.hist_events + rows)
        ev.insert(0, "id", range(1, len(ev) + 1))
        off = len(self.hist_events)
        for (k, rel, sev) in lab:
            self.label("news_relevant", "event", off + k, None, relevant=bool(rel), severity=round(sev, 3))
        self.T["events"] = ev

    def shipments(self):
        r = self.rng
        O = self.T["orders"]
        open_o = O[O.status.isin(["open", "late"]) & O.lane_id.notna()].tail({"small": 40, "medium": 120, "large": 260}[self.size])
        vrows, srows = [], []
        for o in open_o.itertuples():
            lane = self.lane_df.loc[int(o.lane_id)]
            a, b = self.loc_rows[int(lane.origin_loc_id) - 1], self.loc_rows[int(lane.dest_loc_id) - 1]
            tot = max((pd.Timestamp(o.promised_at) - pd.Timestamp(o.ordered_at)).days, 1)
            prog = float(np.clip((self.as_of - pd.Timestamp(o.ordered_at)).days / tot, .02, .98))
            lat, lon = a["lat"] + (b["lat"] - a["lat"]) * prog, a["lon"] + (b["lon"] - a["lon"]) * prog
            vid = None
            if lane["mode"] == "road":
                vid = len(vrows) + 1
                reg = f"{r.choice(['TN', 'KA', 'MH', 'GJ', 'HR'])}{int(r.integers(10, 99))}{chr(65 + int(r.integers(26)))}{chr(65 + int(r.integers(26)))}{int(r.integers(1000, 9999))}"
                hdg = float(math.degrees(math.atan2(b["lon"] - a["lon"], b["lat"] - a["lat"])) % 360)
                vrows.append(dict(id=vid, reg_no=reg, type="truck", driver=f"Driver {vid:03d}", status="in_transit", icon="truck", lat=round(lat, 5), lon=round(lon, 5), heading=round(hdg, 1), speed=round(float(r.uniform(35, 62)), 1), position_source="simulated", illustrative=True))
            srows.append(dict(id=len(srows) + 1, order_id=int(o.id), lane_id=int(o.lane_id), vehicle_id=vid, origin_loc_id=int(lane.origin_loc_id), dest_loc_id=int(lane.dest_loc_id), status="in_transit", cargo=self.P.name[int(o.part_id) - 1], quantity=o.qty,
                              weight_t=round(float(o.qty) * .002, 3), priority=str(r.choice(["normal", "high", "low"], p=[.7, .2, .1])), dispatch_at=pd.Timestamp(o.ordered_at).isoformat(), eta=pd.Timestamp(o.promised_at).isoformat(),
                              distance_remaining_km=round(float(lane.distance_km) * (1 - prog), 1), next_checkpoint=b["name"], lat=round(lat, 5), lon=round(lon, 5), progress=round(prog, 3)))
        self.T["vehicles"] = pd.DataFrame(vrows) if vrows else pd.DataFrame(columns=["id", "reg_no", "type", "driver", "status", "icon", "lat", "lon", "heading", "speed", "position_source", "illustrative"])
        self.T["shipments"] = pd.DataFrame(srows)

    # ------------------------------------------------------------------ assemble
    def run(self):
        self.locations(); self.commodities(); self.parts(); self.suppliers(); self.supplier_parts(); self.price_arrays(); self.lanes(); self.environment(); self.flows(); self.mro(); self.compliance(); self.news(); self.shipments()
        # finalise tables
        L = pd.DataFrame(self.loc_rows); L.insert(0, "id", range(1, len(L) + 1))
        assert all(in_india(a, b) for a, b in zip(L.lat, L.lon)), "location outside India bounds"
        self.T["locations"] = L.drop(columns=[]).round({"lat": 5, "lon": 5})
        self.T["suppliers"] = self.S.drop(columns=[])
        self.T["parts"] = self.P.drop(columns=["level"]).assign(level=self.P.level)
        self.T["supplier_parts"] = self.SP.drop(columns=["base_price", "beta"])
        self.T["bom_levels"] = None
        self.T.pop("bom_levels")
        self.T["labels"] = pd.DataFrame(self.L, columns=["kind", "entity_type", "entity_id", "ts", "detail"])
        return self.T


def write_pack(g: Gen, out: Path) -> dict:
    if out.exists():
        shutil.rmtree(out)
    (out / "labels").mkdir(parents=True)
    manifest = {"company": g.company, "seed": g.seed, "size": g.size, "generator_version": GENERATOR_VERSION, "synthetic": True, "files": {}}
    for name, df in g.T.items():
        if name == "labels":
            for kind, sub in df.groupby("kind"):
                f = out / "labels" / f"{kind}.csv"; sub.to_csv(f, index=False)
                manifest["files"][f"labels/{kind}.csv"] = {"rows": len(sub), "sha256": sha256_file(f)}
            continue
        f = out / f"{name}.csv"; df.to_csv(f, index=False, float_format="%.6g")
        manifest["files"][f"{name}.csv"] = {"rows": len(df), "sha256": sha256_file(f)}
    cfg = g.cfg
    pack = dict(name=cfg["name"], display_name=cfg["display_name"], sector=cfg["sector"], currency=cfg["currency"], fx_note="INR base; no FX modelled", synthetic=True, seed=g.seed, size=g.size, as_of=cfg["as_of"], policy_refs=cfg["policy_schemes"], products=cfg["products"],
                disclaimer="Independent personal project. Synthetic data modelled on public information. Not affiliated with or endorsed by any company named.")
    (out / "pack.yaml").write_text(yaml.safe_dump(pack, sort_keys=True))
    manifest["files"]["pack.yaml"] = {"sha256": sha256_file(out / "pack.yaml")}
    manifest["manifest_sha256"] = __import__("hashlib").sha256(_j(manifest["files"]).encode()).hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return manifest


def generate(company: str, seed: int = 42, size: str = "small", out_root: str | None = None) -> Path:
    g = Gen(company, seed, size); g.run()
    out = Path(out_root or get_settings().packs_dir) / company
    write_pack(g, out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate a synthetic company pack")
    ap.add_argument("--company", required=True); ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--size", default="small", choices=["small", "medium", "large"])
    ap.add_argument("--out", default=None); ap.add_argument("--load", action="store_true", help="load into SQLite after generating")
    a = ap.parse_args(argv)
    out = generate(a.company, a.seed, a.size, a.out)
    m = json.loads((out / "manifest.json").read_text())
    print(f"generated {out} manifest={m['manifest_sha256'][:12]} rows=" + ", ".join(f"{k.split('.')[0]}:{v['rows']}" for k, v in m['files'].items() if 'rows' in v and not k.startswith('labels')))
    if a.load:
        from simulator.loader import load_pack
        print("loaded pack id", load_pack(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
