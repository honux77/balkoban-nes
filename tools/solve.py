#!/usr/bin/env python3
"""
solve.py - push-optimal Sokoban solver (BFS over box configurations)

Library:  load_levels(path) -> [Level],  solve(level) -> Result
CLI:      python3 tools/solve.py maps/x.txt [N ...]      solve level N (1-based)
          python3 tools/solve.py maps/x.txt --all        solve every level

Result: pushes (optimal), moves (of the found solution, not move-optimal),
        explored (box configurations expanded = rough difficulty), lurd string.
"""
import sys, time, re
from collections import deque

DIRS = {'u': (0, -1), 'd': (0, 1), 'l': (-1, 0), 'r': (1, 0)}

class Level:
    def __init__(self, rows, meta=None):
        self.rows = rows
        self.meta = meta or {}
        self.h = len(rows)
        self.w = max(len(r) for r in rows)
        self.walls, self.goals, boxes = set(), set(), set()
        self.player = None
        for y, r in enumerate(rows):
            for x, c in enumerate(r):
                if c == '#': self.walls.add((x, y))
                if c in '.+*': self.goals.add((x, y))
                if c in '$*': boxes.add((x, y))
                if c in '@+': self.player = (x, y)
        self.boxes = frozenset(boxes)
        self.floor = self._reachable_floor()
        self.dead = self._dead_squares()
        self.push_dist = self._push_distances()

    def title(self):
        return self.meta.get('Title', '')

    def _reachable_floor(self):
        seen, q = {self.player}, deque([self.player])
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                n = (x + dx, y + dy)
                if n not in self.walls and n not in seen and 0 <= n[0] < self.w and 0 <= n[1] < self.h:
                    seen.add(n); q.append(n)
        return seen

    def _dead_squares(self):
        """Cells from which a box can never reach a goal (reverse pull search)."""
        live, q = set(self.goals), deque(self.goals)
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                b = (x + dx, y + dy)          # box came from here...
                p = (x + 2 * dx, y + 2 * dy)  # ...pushed by player standing here
                if b in self.floor and p in self.floor and b not in live:
                    live.add(b); q.append(b)
        return self.floor - live

    def _push_distances(self):
        """Minimum pushes from each cell to the nearest goal, ignoring other boxes."""
        dist = {g: 0 for g in self.goals}
        q = deque(self.goals)
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                b, p = (x + dx, y + dy), (x + 2 * dx, y + 2 * dy)
                if b in self.floor and p in self.floor and b not in dist:
                    dist[b] = dist[(x, y)] + 1
                    q.append(b)
        return dist

class Result:
    def __init__(self, pushes, moves, explored, lurd, seconds):
        self.pushes, self.moves, self.explored = pushes, moves, explored
        self.lurd, self.seconds = lurd, seconds

def _reach(level, start, boxes):
    """Cells the player can reach without pushing; returns parent map."""
    par = {start: None}
    q = deque([start])
    while q:
        c = q.popleft()
        for d, (dx, dy) in DIRS.items():
            n = (c[0] + dx, c[1] + dy)
            if n in level.floor and n not in boxes and n not in par:
                par[n] = (c, d); q.append(n)
    return par

def _path(par, target):
    out = []
    while par[target] is not None:
        target, d = par[target]
        out.append(d)
    return ''.join(reversed(out))

def solve(level, max_states=2_000_000):
    t0 = time.time()
    goals = level.goals
    start_reach = _reach(level, level.player, level.boxes)
    key0 = (min(start_reach), level.boxes)
    if level.boxes <= goals:
        return Result(0, 0, 0, '', 0.0)
    # parent: state -> (prev_state, player_pos_before_push, push_dir)
    parent = {key0: None}
    q = deque([(level.player, level.boxes, key0)])
    explored = 0
    while q:
        player, boxes, key = q.popleft()
        explored += 1
        if explored > max_states:
            return None
        par = _reach(level, player, boxes)
        for b in boxes:
            for d, (dx, dy) in DIRS.items():
                stand = (b[0] - dx, b[1] - dy)
                dest = (b[0] + dx, b[1] + dy)
                if stand not in par or dest not in level.floor or dest in boxes or dest in level.dead:
                    continue
                nb = (boxes - {b}) | {dest}
                nreach = _reach(level, b, nb)
                nkey = (min(nreach), nb)
                if nkey in parent:
                    continue
                parent[nkey] = (key, player, stand, d)
                if nb <= goals:
                    return _finish(level, parent, nkey, explored, t0)
                q.append((b, nb, nkey))
    return None   # unsolvable

def _frozen(level, boxes, b):
    """2x2 block of walls/boxes around b containing a box off-goal: deadlock."""
    solid = lambda c: c in boxes or c in level.walls or c not in level.floor
    for ox in (-1, 0):
        for oy in (-1, 0):
            cells = [(b[0] + ox + i, b[1] + oy + j) for i in (0, 1) for j in (0, 1)]
            if all(solid(c) for c in cells) and \
               any(c in boxes and c not in level.goals for c in cells):
                return True
    return False

def _matching_heuristic(level):
    """Min-cost one-to-one box->goal assignment of push distances (exact DP
    over goal subsets, cached). Admissible: each goal holds one box."""
    goal_list = sorted(level.goals)
    gdist = {}
    for gi, g in enumerate(goal_list):            # per-goal pull distances
        dist = {g: 0}
        q = deque([g])
        while q:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                b, p = (x + dx, y + dy), (x + 2 * dx, y + 2 * dy)
                if b in level.floor and p in level.floor and b not in dist:
                    dist[b] = dist[(x, y)] + 1
                    q.append(b)
        gdist[gi] = dist
    INF = 1 << 20
    cache = {}
    def h(boxes):
        v = cache.get(boxes)
        if v is not None:
            return v
        bl = list(boxes)
        n = len(goal_list)
        best = {0: 0}                               # used-goal mask -> cost
        for b in bl:
            nxt = {}
            for mask, cost in best.items():
                for gi in range(n):
                    if mask & (1 << gi):
                        continue
                    d = gdist[gi].get(b, INF)
                    if d >= INF:
                        continue
                    m2, c2 = mask | (1 << gi), cost + d
                    if c2 < nxt.get(m2, INF):
                        nxt[m2] = c2
            best = nxt
        v = min(best.values()) if best else INF
        if len(cache) < 2_000_000:
            cache[boxes] = v
        return v
    return h

def solve_astar(level, max_states=5_000_000, weight=1):
    """Push-optimal A* (sum of per-box push distances is admissible and
    consistent) with frozen 2x2 deadlock pruning. Far fewer states than BFS
    on large levels; 'explored' is therefore not comparable with solve().
    weight > 1 = weighted A*: much faster, no longer push-optimal."""
    import heapq, itertools
    t0 = time.time()
    goals = level.goals
    h = _matching_heuristic(level)
    key0 = (min(_reach(level, level.player, level.boxes)), level.boxes)
    if level.boxes <= goals:
        return Result(0, 0, 0, '', 0.0)
    parent = {key0: None}
    best_g = {key0: 0}
    tie = itertools.count()
    heap = [(weight * h(level.boxes), 0, next(tie), level.player, level.boxes, key0)]
    explored = 0
    while heap:
        f, g, _, player, boxes, key = heapq.heappop(heap)
        if best_g.get(key, 1 << 30) < g:
            continue
        if boxes <= goals:
            return _finish(level, parent, key, explored, t0)
        explored += 1
        if explored > max_states:
            return None
        par = _reach(level, player, boxes)
        for b in boxes:
            for d, (dx, dy) in DIRS.items():
                stand = (b[0] - dx, b[1] - dy)
                dest = (b[0] + dx, b[1] + dy)
                if stand not in par or dest not in level.floor or dest in boxes or dest in level.dead:
                    continue
                nb = (boxes - {b}) | {dest}
                if _frozen(level, nb, dest):
                    continue
                nkey = (min(_reach(level, b, nb)), nb)
                ng = g + 1
                if best_g.get(nkey, 1 << 30) <= ng:
                    continue
                best_g[nkey] = ng
                parent[nkey] = (key, player, stand, d)
                heapq.heappush(heap, (ng + weight * h(nb), ng, next(tie), b, nb, nkey))
    return None

def _finish(level, parent, key, explored, t0):
    # Walk back through pushes, then rebuild the full move string forwards
    pushes = []
    while parent[key] is not None:
        prev, player_before, stand, d = parent[key]
        pushes.append((prev, player_before, stand, d))
        key = prev
    pushes.reverse()
    lurd = []
    player, boxes = level.player, set(level.boxes)
    for _, _, stand, d in pushes:
        lurd.append(_path(_reach(level, player, boxes), stand))
        dx, dy = DIRS[d]
        b = (stand[0] + dx, stand[1] + dy)
        boxes.remove(b); boxes.add((b[0] + dx, b[1] + dy))
        player = b
        lurd.append(d.upper())
    s = ''.join(lurd)
    return Result(len(pushes), len(s), explored, s, time.time() - t0)

def verify(level, lurd):
    """Replay a solution; True if every move is legal and all boxes end on goals."""
    player, boxes = level.player, set(level.boxes)
    for c in lurd:
        dx, dy = DIRS[c.lower()]
        n = (player[0] + dx, player[1] + dy)
        if n not in level.floor:
            return False
        if n in boxes:
            b2 = (n[0] + dx, n[1] + dy)
            if b2 not in level.floor or b2 in boxes or not c.isupper():
                return False
            boxes.remove(n); boxes.add(b2)
        elif c.isupper():
            return False
        player = n
    return boxes <= level.goals

def load_levels(path):
    levels, cur, meta = [], [], {}
    chars = set('# @+$*.')
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\n\r')
            if line and all(c in chars for c in line):
                if not cur and levels and meta is levels[-1].meta:
                    meta = {}
                cur.append(line)
                continue
            if cur:
                levels.append(Level(cur, {})); cur = []
                meta = levels[-1].meta
            m = re.match(r'(\w+): (.*)', line)
            if m and levels:
                levels[-1].meta[m.group(1)] = m.group(2)
    if cur:
        levels.append(Level(cur, {}))
    return levels

def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__); return
    levels = load_levels(args[0])
    picks = range(1, len(levels) + 1) if '--all' in args else [int(a) for a in args[1:]]
    for n in picks:
        lv = levels[n - 1]
        r = solve(lv)
        if r is None:
            print(f'{n:3}  unsolved')
            continue
        print(f'{n:3}  {lv.w:2}x{lv.h:<2} boxes={len(lv.boxes)} pushes={r.pushes:3} '
              f'moves={r.moves:4} limit={lv.meta.get("Limit", "-"):>4} '
              f'explored={r.explored:7} {r.seconds:5.1f}s  {r.lurd if "--all" not in args else ""}')

if __name__ == '__main__':
    main()
