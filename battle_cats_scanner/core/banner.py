from core.gacha import GachaPool


class Banner:

    @property
    def display_name(self):
        festival_names = (
            ("超極ネコ祭", "Superfest"),
            ("超ネコ祭", "Uberfest"),
            ("極ネコ祭", "Epicfest"),
        )
        for japanese_name, english_name in festival_names:
            if japanese_name in self.name:
                return f"{english_name} ({self.name})"
        return self.name

    def set_rates(
            self,
            rare,
            super_,
            uber,
            legend,
    ):
        self.pool.set_rates(rare, super_, uber, legend)

    def __init__(
        self,
        name,
        rare_rate,
        super_rate,
        uber_rate,
        legend_rate,
        rare_ids,
        super_ids,
        uber_ids,
        legend_ids,
    ):

        self.name = name

        self.pool = GachaPool(

            rare_rate=rare_rate,
            super_rate=super_rate,
            uber_rate=uber_rate,
            legend_rate=legend_rate,

            slots={
                2: rare_ids,
                3: super_ids,
                4: uber_ids,
                5: legend_ids,
            }

        )

    def __repr__(self):

        return f"<Banner {self.name}>"