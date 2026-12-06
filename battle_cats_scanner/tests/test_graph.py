from core.gacha import GachaPool
from core.graph import Graph

pool = GachaPool(
    rare_rate=7000,
    super_rate=2500,
    uber_rate=500,
    legend_rate=0,
    slots={
        2: [0, 1, 2],
        3: [0, 1],
        4: [0],
        5: []
    }
)

graph = Graph(pool, 123456789)
graph.build(30)
graph.print()