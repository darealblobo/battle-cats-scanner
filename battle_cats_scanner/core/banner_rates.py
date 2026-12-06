from data.banner_rates import BANNER_RATES


def apply_rate_preset(banner, preset):

    rates = BANNER_RATES[preset]

    banner.set_rates(

        rare=rates["rare"],
        super_=rates["super"],
        uber=rates["uber"],
        legend=rates["legend"],

    )