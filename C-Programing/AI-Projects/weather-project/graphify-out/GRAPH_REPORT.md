# Graph Report - wehater-porject  (2026-11-28)

## Corpus Check
- Corpus is ~7,485 words - fits in a single context window. You may not need a graph.

## Summary
- 107 nodes · 199 edges · 8 communities (7 shown, 1 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 6 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7

## God Nodes (most connected - your core abstractions)
1. `wnd_proc()` - 13 edges
2. `App` - 11 edges
3. `train()` - 9 edges
4. `train()` - 9 edges
5. `update_forecast()` - 7 edges
6. `fetch_thread()` - 7 edges
7. `forecast()` - 7 edges
8. `get_features()` - 6 edges
9. `build()` - 6 edges
10. `make()` - 6 edges

## Surprising Connections (you probably didn't know these)
- `main()` --calls--> `build_model()`  [INFERRED]
  gui/gui.c → main.c
- `feels_like()` --calls--> `dew_point()`  [INFERRED]
  gui/gui.c → main.c
- `update_forecast()` --calls--> `forecast()`  [INFERRED]
  gui/gui.c → main.c
- `wnd_proc()` --calls--> `forecast()`  [INFERRED]
  gui/gui.c → main.c
- `work()` --calls--> `fetch_city()`  [EXTRACTED]
  app.py → world.py

## Import Cycles
- None detected.

## Communities (8 total, 1 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.14
Nodes (11): build(), compute_scaling(), dew_point(), evaluate(), get_features(), main(), mean_squared_error(), Model (+3 more)

### Community 1 - "Community 1"
Cohesion: 0.15
Nodes (5): App, describe(), feels_like(), main(), wear_advice()

### Community 2 - "Community 2"
Cohesion: 0.39
Nodes (11): build_model(), compute_scaling(), dew_point(), evaluate(), forecast(), get_features(), main(), mean_squared_error() (+3 more)

### Community 3 - "Community 3"
Cohesion: 0.18
Nodes (4): work(), fetch(), fetch_city(), fetch_many()

### Community 4 - "Community 4"
Cohesion: 0.23
Nodes (6): fetch_thread(), http_get(), json_num(), json_str(), main(), url_encode()

### Community 5 - "Community 5"
Cohesion: 0.38
Nodes (6): feels_like(), read_value(), set_text(), start_fetch(), update_forecast(), wear_advice()

### Community 6 - "Community 6"
Cohesion: 0.29
Nodes (3): is_wet(), wmo_text(), wnd_proc()

## Knowledge Gaps
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `App` connect `Community 1` to `Community 3`?**
  _High betweenness centrality (0.119) - this node is a cross-community bridge._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.13538461538461538 - nodes in this community are weakly interconnected._
- **Why does `wnd_proc()` connect `Community 6` to `Community 2`, `Community 4`, `Community 5`, `Community 7`?**
  _High betweenness centrality (0.088) - this node is a cross-community bridge._