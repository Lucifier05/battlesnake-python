# Krish's Battlesnake (Python)

![CI](https://github.com/YOUR-USERNAME/battlesnake-python/actions/workflows/ci.yml/badge.svg)

An AI for [Battlesnake](https://play.battlesnake.com), a multiplayer version of Snake where every snake is controlled by a web server. Each turn, the game engine sends my server the full board as JSON, and my code has about 500 ms to reply with a move: `up`, `down`, `left` or `right`.

The snake doesn't follow a fixed path. Every turn it **scores all four moves** against a set of rules (safety, space, territory, food) and picks the highest score.

## How it decides a move

For each possible move, the snake runs these checks in order:

| # | Rule | How it works |
| --- | --- | --- |
| 1 | **Stay on the board** | Moves off the edge are thrown out (except on "wrapped" maps, where the board loops around). |
| 2 | **Don't hit a body** | Any square occupied next turn by any snake is thrown out. Tails are treated as free, because they move away, unless that snake just ate or is an enemy next to food (it might eat, and then its tail stays). |
| 3 | **Head-to-head fights** | If an enemy that's the same length or longer could move into the same square, the move gets a big penalty (I'd lose). If I'm longer, it's a bonus (I'd win). |
| 4 | **Room to breathe (flood fill)** | A breadth-first search counts how many squares I could reach after the move. If it's fewer than my body length (plus one if the move eats food, since I'll grow), it's a trap and gets a heavy penalty. |
| 4 | **Enemy can close the door** | The same flood fill again, but treating squares that enemies could move into as walls. Catches moves where an enemy can cut me off next turn. |
| 4a | **Look one move ahead** | Counts how many safe exits I'd have after the move. Zero or one exit is penalized. |
| 4b | **Can I reach my own tail?** | If there's a path to my tail, I can always follow it in a loop and never get trapped, so that's a bonus. |
| 4c | **Territory (Voronoi)** | A multi-source BFS works out which squares I can reach before any enemy can. Moves that give me more of the board score higher. |
| 4d | **Stay off walls** | When enemies are around, wall squares get a small penalty, since that's where snakes get pinned. |
| 5 | **Food, only when it helps** | Chases the nearest food (BFS distance) when health is low or I'm not clearly the longest snake. Otherwise avoids food, since extra length just fills up the board. |
| 6 | **Hazards** | Hazard squares (Royale maps) drain health, so they're penalized, and more heavily when health is already low. |

If several moves tie for the best score, one is picked at random. If every move is fatal, it picks any move.

## How it's built

- **`main.py`**: the snake's logic.
  - Scoring weights at the top as named constants (`TRAP`, `TERRITORY_PER_SQUARE`, ...), so the strategy can be tuned in one place.
  - `Board` class: reads the game state and provides the search helpers: `flood_fill`, `can_reach`, `territory` and `food_distance`. All of them are breadth-first searches using `collections.deque`.
  - `read_situation()`: works out everything about the turn that doesn't depend on the move (where enemy heads can go, which squares are dangerous, whether I'm hungry).
  - `score_move()`: scores one possible move with the rules above. Kept separate from `move()` so each rule can be unit tested.
  - `move()`: scores all four directions and returns the best one.
- **`tests/test_main.py`**: 13 pytest tests, each building a small hand-made board to check one rule.
- **`.github/workflows/ci.yml`**: GitHub Actions runs the tests on every push and pull request.
- **`server.py`**: a small Flask web server that exposes the four endpoints the game engine calls:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/` | Snake info and appearance |
| `POST` | `/start` | A game is starting |
| `POST` | `/move` | Return the next move (called every turn) |
| `POST` | `/end` | The game is over |

## Run it locally

Requires Python 3.10 or newer.

```bash
pip install -r requirements.txt
python main.py
```

The server listens on port 8000. The game engine needs a public URL, so expose it with a tunnel:

```bash
ngrok http 8000
```

Then go to play.battlesnake.com, create a Battlesnake, paste the ngrok URL, and click **Ping**.

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

Example test: an enemy body walls off a 3-square pocket, my snake is 5 long, so the test checks it goes up into open space instead of into the pocket.

## Run it with Docker

```bash
docker build -t battlesnake-python .
docker run -p 8000:8000 battlesnake-python
```

## Reading the logs

Every turn prints the score for each move, for example:

```
TURN 12: up  scores={'up': 140, 'left': -460, 'right': 85}
```

A very negative score means that move is a trap, a losing head-to-head, or leaves no way out. Reading these logs after a loss is the main way I debug and tune the strategy.

## What's next

- [ ] Look more than one move ahead (minimax or a short simulation)
- [ ] Tune the scoring weights by replaying lost games

## Credits

Built on the official [Battlesnake Python starter](https://github.com/BattlesnakeOfficial/starter-snake-python) (MIT License). The server setup comes from the starter; the move strategy in `main.py` is my own.
