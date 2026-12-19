import pytest
from ml.evidence import reliability, gain_importance
from optimiser.sourcing import Candidate, solve, verify


def quote(i, price=10, loc=70, risk=.05, carbon=0, moq=0, known=True):
    return Candidate(i, str(i), price, price + carbon, moq, 100, 10, loc, loc, False, 0, 0, risk, 0, carbon, 0, 0, 0, failure_known=known)


def test_strict_minimum_and_positive_allocations():
    assert solve([quote(1)], 100, min_sources=2)['status'] == 'infeasible'
    r = solve([quote(1), quote(2, price=20)], 100, min_sources=2)
    assert r['status'] == 'optimal' and len(r['allocation']) == 2
    assert min(a['qty'] for a in r['allocation']) >= 1
    assert solve([quote(1,moq=101)],100)['status'] == 'infeasible'


def test_local_content_uses_percentage_points():
    rows = [quote(1, loc=20), quote(2, price=20, loc=80)]
    r = solve(rows, 100, loc_min=.6)
    assert r['status'] == 'optimal'
    assert sum(a['qty'] * a['localised_pct'] for a in r['allocation']) >= 5999.99
    assert verify({'allocation':[{'supplier_id':1,'qty':100}]},rows,100,loc_min=.6)
    assert solve(rows, 100, loc_min=.95)['status'] == 'infeasible'


def test_risk_filter_requires_known_probability():
    rows = [quote(1, risk=.2), quote(2, price=20, risk=.01), quote(3, known=False)]
    r = solve(rows, 100, max_failure=.1)
    assert [a['supplier_id'] for a in r['allocation']] == [2]
    assert solve(rows,100,max_failure=.1,min_sources=2)['status']=='infeasible'


def test_carbon_weight_changes_choice_not_reported_cost():
    rows=[quote(1,price=10,carbon=4),quote(2,price=15,carbon=0)]
    assert solve(rows,100)['allocation'][0]['supplier_id']==1
    r=solve(rows,100,carbon_weight=3)
    assert r['allocation'][0]['supplier_id']==2 and r['total_landed_cost']==1500


def test_reliability_endpoints_and_empty_bins():
    result=reliability([0,1,1,0],[0,.2,1,float('nan')],5)
    assert sum(x['count'] for x in result)==3
    assert result[-1]['mean_predicted']==1 and result[-1]['observed']==1
    assert reliability([],[])==[]
    with pytest.raises(ValueError): reliability([1],[.1,.2])


def test_gain_normalised():
    class Model:
        booster_=type('Booster',(),{'feature_importance':lambda self,importance_type:[1,3]})()
    result=gain_importance(Model(),['a','b'])
    assert result==[{'feature':'b','share':.75},{'feature':'a','share':.25}]
