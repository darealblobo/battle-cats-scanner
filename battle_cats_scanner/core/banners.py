from core.banner import Banner

TEST_BANNER = Banner(

    name="Test Banner",

    rare_rate=6970,
    super_rate=2500,
    uber_rate=500,
    legend_rate=30,

    rare_ids=list(range(1, 51)),
    super_ids=list(range(51, 81)),
    uber_ids=list(range(81, 91)),
    legend_ids=[92],
)

BANNERS = {
    TEST_BANNER.name: TEST_BANNER,
}


def get_banner(name):
    return BANNERS[name]


def list_banners():
    return list(BANNERS.keys())