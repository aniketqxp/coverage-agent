from toy_pricing import shipping_cost


def test_light_parcel():
    assert shipping_cost(1) == 5
