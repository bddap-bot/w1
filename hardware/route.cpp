// Negotiated-congestion router (PathFinder) on a 0.05 mm grid.
// Pad kinds: S surface, H plated hole, N bare hole, V area closed to vias.
// usage: route pads.txt routes.csv seed iterations polish
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <numeric>
#include <queue>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <vector>
using namespace std;

// WIDTH, HEIGHT, CORNER, ANTENNA, CLEAR, EDGE, VIA and TRACKS come from board.py through route.py.
const double G = .05, HOLE_GAP = .50;
const double PTH_CLEAR = .25, PTH_VIA = .45, OWN_VIA = .10;
const double SAG = .003;  // for polygons standing in for round corners, and for diagonal steps past a pad corner
const double HALF[2] = {TRACKS};  // signal, power
const int NX = int(WIDTH / G) + 1, NY = int(HEIGHT / G) + 1, N = NX * NY, L = 3;
const char *NAMES[L] = {"F.Cu", "In2.Cu", "B.Cu"};
const float LAYER_COST[L] = {1, 2.2f, 1};
const float VIA_COST = 14, BEND = .6f, NARROW = 3;
const int FREE = -1, BLOCKED = -2;

struct Pt { double x, y; };
struct Pad { string name; int net; int layers; char kind; Pt c; vector<Pt> poly; vector<int> cells; };
struct Step { int from, to; };
struct Net {
    string name; bool power = false, plane = false, quiet = false; vector<int> pads;
    vector<vector<int>> paths;  // states, layer*N+cell
    vector<int> track, via;     // stamped cells
    set<int> vias;
    double span = 0;
};

vector<Pad> pads;
vector<Net> nets;
vector<int> fixedTrack[2], fixedVia;      // owner net per cell
vector<uint16_t> occTrack[2], occVia;
vector<float> histTrack[2], histVia;

double seg(Pt p, Pt a, Pt b) {
    double dx = b.x - a.x, dy = b.y - a.y, d = dx * dx + dy * dy;
    double t = d ? max(0., min(1., ((p.x - a.x) * dx + (p.y - a.y) * dy) / d)) : 0;
    return hypot(p.x - a.x - t * dx, p.y - a.y - t * dy);
}
double dist(Pt p, const vector<Pt> &q) {  // negative inside
    double d = 1e9; bool in = false;
    for (size_t i = 0, j = q.size() - 1; i < q.size(); j = i++) {
        d = min(d, seg(p, q[i], q[j]));
        if ((q[i].y > p.y) != (q[j].y > p.y) &&
            p.x < (q[j].x - q[i].x) * (p.y - q[i].y) / (q[j].y - q[i].y) + q[i].x) in = !in;
    }
    return in ? -d : d;
}
Pt at(int c) { return {(c % NX) * G, (c / NX) * G}; }
void claim(int &cell, int net) {
    if (cell == FREE) cell = net; else if (cell != net) cell = BLOCKED;
}
double edge(Pt p) {
    double x = min(p.x, WIDTH - p.x), y = min(p.y, HEIGHT - p.y);
    if (x < CORNER && y < CORNER) return CORNER - hypot(CORNER - x, CORNER - y);
    return min(x, y);
}

void load(const char *file) {
    ifstream in(file); string line; map<string, int> ids;
    while (getline(in, line)) {
        istringstream s(line); Pad p; string net, lay; int n;
        s >> p.name >> net >> lay >> p.kind >> p.c.x >> p.c.y >> n;
        p.poly.resize(n); for (auto &q : p.poly) s >> q.x >> q.y;
        p.layers = (lay.find('F') != string::npos) | (lay.find('M') != string::npos) << 1 | (lay.find('B') != string::npos) << 2;
        p.net = BLOCKED;
        if (net != "-") {
            if (!ids.count(net)) {
                ids[net] = nets.size(); nets.push_back({net});
                nets.back().power = net == "VBUS" || net == "SYS" || net == "BAT";
                nets.back().plane = net == "GND" || net == "V3";
                nets.back().quiet = net == "XL1" || net == "XL2";
            }
            p.net = ids[net]; nets[p.net].pads.push_back(pads.size());
        }
        pads.push_back(p);
    }
}

void obstacles() {
    for (int k = 0; k < 2; k++) {
        fixedTrack[k].assign(L * N, FREE); occTrack[k].assign(L * N, 0); histTrack[k].assign(L * N, 0);
        for (int c = 0; c < N; c++) {
            Pt p = at(c);
            if (edge(p) < EDGE + HALF[k] - 1e-6 || p.y < ANTENNA + HALF[k] - 1e-6)
                for (int l = 0; l < L; l++) fixedTrack[k][l * N + c] = BLOCKED;
        }
    }
    fixedVia.assign(N, FREE); occVia.assign(N, 0); histVia.assign(N, 0);
    for (int c = 0; c < N; c++) {
        Pt p = at(c);
        if (edge(p) < EDGE + VIA - 1e-6 || p.y < ANTENNA + VIA - 1e-6) fixedVia[c] = BLOCKED;
    }
    for (auto &p : pads) {
        double x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
        for (auto q : p.poly) x0 = min(x0, q.x), x1 = max(x1, q.x), y0 = min(y0, q.y), y1 = max(y1, q.y);
        double clear = p.kind == 'S' ? CLEAR : PTH_CLEAR, via = p.kind == 'S' ? CLEAR : p.kind == 'V' ? 0 : PTH_VIA;
        int best = -1; double bd = 1e9;
        for (int y = max(0, int((y0 - 1) / G)); y <= min(NY - 1, int((y1 + 1) / G) + 1); y++)
            for (int x = max(0, int((x0 - 1) / G)); x <= min(NX - 1, int((x1 + 1) / G) + 1); x++) {
                int c = y * NX + x; double d = dist(at(c), p.poly);
                for (int k = 0; k < 2; k++) if (d < clear + HALF[k] + SAG)
                    for (int l = 0; l < L; l++) if (p.layers >> l & 1) claim(fixedTrack[k][l * N + c], p.net);
                if (d < OWN_VIA + VIA - 1e-4) fixedVia[c] = BLOCKED;
                else if (d < via + VIA + (p.kind == 'S' ? SAG : 0)) claim(fixedVia[c], p.net);
                double e = hypot(at(c).x - p.c.x, at(c).y - p.c.y);
                if (d < -.05) p.cells.push_back(c);
                if (d < 0 && e < bd) bd = e, best = c;
            }
        if (p.cells.empty() && best >= 0) p.cells.push_back(best);
    }
}

vector<vector<pair<int, int>>> discs;  // dx,dy
vector<pair<int, int>> disc(double r) {
    vector<pair<int, int>> out; int n = int(r / G) + 1;
    for (int y = -n; y <= n; y++) for (int x = -n; x <= n; x++)
        if (hypot(x, y) * G < r - 1e-4) out.push_back({x, y});
    return out;
}
vector<int> mark; int stampId = 0;

void unstamp(Net &n) {
    for (int c : n.track) occTrack[c / (L * N)][c % (L * N)]--;
    for (int c : n.via) occVia[c]--;
    n.track.clear(); n.via.clear();
}
bool wide(const Net &n, int net, int state) {
    int o = fixedTrack[1][state];
    return n.power && (o == FREE || o == net);
}
void stamp(int net, size_t first = 0) {
    Net &n = nets[net]; ++stampId;
    for (int c : n.track) mark[c] = stampId;
    for (int c : n.via) mark[2 * L * N + c] = stampId;
    auto put = [&](int c, const vector<pair<int, int>> &d, int base, bool via) {
        int x0 = c % NX, y0 = c / NX;
        for (auto [dx, dy] : d) {
            int x = x0 + dx, y = y0 + dy;
            if (x < 0 || y < 0 || x >= NX || y >= NY) continue;
            int i = base + y * NX + x;
            if (mark[i] == stampId) continue;
            mark[i] = stampId;
            if (via) occVia[y * NX + x]++, n.via.push_back(y * NX + x);
            else occTrack[i / (L * N)][i % (L * N)]++, n.track.push_back(i);
        }
    };
    static vector<pair<int, int>> tt[2][2], tv[2], vt[2], vv;
    if (vv.empty()) {
        for (int a = 0; a < 2; a++) {
            for (int b = 0; b < 2; b++) tt[a][b] = disc(HALF[a] + CLEAR + HALF[b]);
            tv[a] = disc(HALF[a] + CLEAR + VIA); vt[a] = tv[a];
        }
        vv = disc(VIA + CLEAR + VIA);
    }
    for (size_t i = first; i < n.paths.size(); i++) {
        auto &p = n.paths[i];
        for (size_t j = 0; j < p.size(); j++) {
            int s = p[j], c = s % N, l = s / N, a = wide(n, net, s);
            for (int b = 0; b < 2; b++) put(c, tt[a][b], (b * L + l) * N, false);
            put(c, tv[a], 2 * L * N, true);
            if (j && p[j - 1] % N == c && p[j - 1] != s) {
                for (int b = 0; b < 2; b++) for (int m = 0; m < L; m++) put(c, vt[b], (b * L + m) * N, false);
                put(c, vv, 2 * L * N, true);
            }
        }
    }
}

vector<float> g; vector<int> from, seen; int epoch = 0;
struct Q { float f; int s; bool operator<(const Q &o) const { return f > o.f; } };
float pressure = .5;

// Plane nets stop at any legal via; others stop at the goal pad.
bool connect(int net, const vector<int> &start, int goal) {
    Net &n = nets[net]; ++epoch;
    priority_queue<Q> q;
    Pt t = goal >= 0 ? pads[goal].c : Pt{0, 0}; double r = 0;
    set<int> ends;
    if (goal >= 0) for (int c : pads[goal].cells) {
        r = max(r, hypot(at(c).x - t.x, at(c).y - t.y) / G);
        for (int l = 0; l < L; l++) if (pads[goal].layers >> l & 1) ends.insert(l * N + c);
    }
    auto h = [&](int s) -> float {
        if (goal < 0) return 0;
        double dx = abs(at(s % N).x - t.x) / G, dy = abs(at(s % N).y - t.y) / G;
        return max(0., max(dx, dy) + .4142 * min(dx, dy) - r * 1.1);
    };
    for (int s : start) { g[s] = 0; seen[s] = epoch; from[s] = -1; q.push({h(s), s}); }
    static const int DX[8] = {1, -1, 0, 0, 1, 1, -1, -1}, DY[8] = {0, 0, 1, -1, 1, -1, 1, -1};
    while (!q.empty()) {
        Q top = q.top(); q.pop(); int s = top.s;
        if (top.f > g[s] + h(s) + 1e-3f) continue;
        int c = s % N, l = s / N, x = c % NX, y = c / NX;
        bool done = goal >= 0 ? ends.count(s) : (from[s] >= 0 && from[s] % N == c && from[s] != s) || (from[s] < 0 && n.vias.count(c));
        if (done) {
            vector<int> path; for (int u = s; u >= 0; u = from[u]) path.push_back(u);
            reverse(path.begin(), path.end());
            for (size_t i = 1; i < path.size(); i++) if (path[i] % N == path[i - 1] % N) n.vias.insert(path[i] % N);
            n.paths.push_back(path);
            return true;
        }
        int dx0 = 0, dy0 = 0;
        if (from[s] >= 0 && from[s] / N == l) { int p = from[s] % N; dx0 = x - p % NX; dy0 = y - p / NX; }
        auto relax = [&](int u, float cost) {
            if (seen[u] == epoch && g[u] <= g[s] + cost) return;
            seen[u] = epoch; g[u] = g[s] + cost; from[u] = s; q.push({g[u] + h(u), u});
        };
        for (int d = 0; d < 8; d++) {
            int nx = x + DX[d], ny = y + DY[d];
            if (nx < 0 || ny < 0 || nx >= NX || ny >= NY) continue;
            int u = l * N + ny * NX + nx, o = fixedTrack[0][u];
            if (o != FREE && o != net) continue;
            bool w = wide(n, net, u);
            float cost = LAYER_COST[l] * (1 + histTrack[w][u]) * (1 + pressure * occTrack[w][u]) * (d < 4 ? 1 : 1.4142f);
            if (n.power && !w) cost *= NARROW;
            if ((dx0 || dy0) && (dx0 != DX[d] || dy0 != DY[d])) cost += BEND * (dx0 * DX[d] + dy0 * DY[d] > 0 ? 1 : 6);
            relax(u, cost);
        }
        bool own = n.vias.count(c);
        if (own || (!n.quiet && (fixedVia[c] == FREE || fixedVia[c] == net))) {
            bool ok = true;
            if (!own) for (int v : n.vias) if (hypot(v % NX - x, v / NX - y) * G < HOLE_GAP - 1e-6) { ok = false; break; }
            if (ok) for (int m = 0; m < L; m++) if (m != l) {
                int u = m * N + c, o = fixedTrack[0][u];
                if (!own && o != FREE && o != net) continue;
                relax(u, own ? .01f : VIA_COST * (1 + histVia[c]) * (1 + pressure * occVia[c]));
            }
        }
    }
    return false;
}

int route(int net) {
    Net &n = nets[net]; unstamp(n); n.paths.clear(); n.vias.clear(); int failed = 0;
    auto states = [&](int p) {
        vector<int> out;
        for (int c : pads[p].cells) for (int l = 0; l < L; l++) if (pads[p].layers >> l & 1) out.push_back(l * N + c);
        return out;
    };
    if (n.plane) {
        for (int p : n.pads) if (pads[p].kind == 'S' && !connect(net, states(p), -1)) failed++;
    } else {
        vector<int> tree = states(n.pads[0]); vector<int> left(n.pads.begin() + 1, n.pads.end()), in{n.pads[0]};
        while (!left.empty()) {
            size_t bi = 0; double bd = 1e9;
            for (size_t i = 0; i < left.size(); i++) for (int a : in) {
                double d = hypot(pads[a].c.x - pads[left[i]].c.x, pads[a].c.y - pads[left[i]].c.y);
                if (d < bd) bd = d, bi = i;
            }
            int p = left[bi]; left.erase(left.begin() + bi);
            if (connect(net, tree, p)) tree.insert(tree.end(), n.paths.back().begin(), n.paths.back().end());
            else failed++;
            auto s = states(p); tree.insert(tree.end(), s.begin(), s.end()); in.push_back(p);
        }
    }
    stamp(net);
    return failed;
}

int conflicts(int net, bool learn) {
    Net &n = nets[net]; int bad = 0;
    for (auto &p : n.paths) for (size_t j = 0; j < p.size(); j++) {
        int s = p[j]; bool w = wide(n, net, s);
        if (occTrack[w][s] > 1) { bad++; if (learn) histTrack[w][s] += .4f; }
        if (j && p[j - 1] % N == s % N && p[j - 1] != s && occVia[s % N] > 1) { bad++; if (learn) histVia[s % N] += .8f; }
    }
    return bad;
}

double length(const Net &n) {
    double sum = 0;
    for (auto &p : n.paths) for (size_t j = 1; j < p.size(); j++) {
        int a = p[j - 1], b = p[j];
        if (a % N == b % N) sum += VIA_COST;
        else sum += LAYER_COST[a / N] * (abs(a % NX - b % NX) + abs(a / NX - b / NX) == 1 ? 1 : 1.4142);
    }
    return sum;
}

// Reroute one net at a time in the finished board; keep only what is shorter and free of conflicts.
void polish(vector<int> order, int rounds, mt19937 &rng) {
    pressure = 200;
    for (auto &h : histTrack) fill(h.begin(), h.end(), 0);
    fill(histVia.begin(), histVia.end(), 0);
    for (int r = 0; r < rounds; r++) {
        shuffle(order.begin(), order.end(), rng); double total = 0;
        for (int i : order) {
            auto paths = nets[i].paths; auto vias = nets[i].vias; double before = length(nets[i]);
            if (route(i) || conflicts(i, false) || length(nets[i]) >= before) {
                unstamp(nets[i]); nets[i].paths = paths; nets[i].vias = vias; stamp(i);
            }
            total += length(nets[i]);
        }
        fprintf(stderr, "polish %d: cost %.0f\n", r + 1, total);
    }
}

// Tie the ground pours together wherever a via fits.
void stitch(double pitch) {
    for (size_t i = 0; i < nets.size(); i++) if (nets[i].name == "GND") {
        Net &n = nets[i];
        for (int y = 0; y < NY; y += 4) for (int x = 0; x < NX; x += 4) {
            int c = y * NX + x;
            if ((fixedVia[c] != FREE && fixedVia[c] != int(i)) || occVia[c] > count(n.via.begin(), n.via.end(), c)) continue;
            bool near = false;
            for (int v : n.vias) near |= hypot(v % NX - x, v / NX - y) * G < pitch;
            if (!near) n.vias.insert(c);
        }
    }
}

string spot(int net) {
    Net &n = nets[net]; char b[60] = "";
    for (auto &p : n.paths) for (int s : p) if (occTrack[wide(n, net, s)][s] > 1)
        snprintf(b, sizeof b, "(%.2f %.2f %s)", at(s % N).x, at(s % N).y, NAMES[s / N]);
    return b;
}

void save(const char *file) {
    ofstream out(file); out << "net,kind,x1,y1,x2,y2,width\n"; char b[200];
    for (size_t i = 0; i < nets.size(); i++) {
        Net &n = nets[i]; set<string> lines;
        for (auto &p : n.paths) {
            size_t a = 0;
            while (a + 1 < p.size()) {
                if (p[a] % N == p[a + 1] % N) { a++; continue; }
                size_t e = a + 1; int d = p[e] - p[a]; bool w = wide(n, i, p[a]) && wide(n, i, p[e]);
                while (e + 1 < p.size() && p[e + 1] - p[e] == d && p[e + 1] / N == p[e] / N && (wide(n, i, p[e + 1]) && wide(n, i, p[e])) == w) e++;
                int u = min(p[a], p[e]), v = max(p[a], p[e]); Pt q = at(u % N), r = at(v % N);
                snprintf(b, sizeof b, "%s,%s,%.2f,%.2f,%.2f,%.2f,%.2f\n", n.name.c_str(), NAMES[u / N], q.x, q.y, r.x, r.y, 2 * HALF[w]);
                lines.insert(b); a = e;
            }
        }
        for (int c : n.vias) { Pt q = at(c); snprintf(b, sizeof b, "%s,via,%.2f,%.2f,,,\n", n.name.c_str(), q.x, q.y); lines.insert(b); }
        for (auto &l : lines) out << l;
    }
}

int main(int argc, char **argv) {
    load(argv[1]); mt19937 rng(atoi(argv[3])); int iterations = atoi(argv[4]);
    obstacles(); mark.assign((2 * L + 1) * N, 0); g.resize(L * N); from.resize(L * N); seen.assign(L * N, 0);
    vector<int> order;
    for (size_t i = 0; i < nets.size(); i++) {
        auto &n = nets[i]; if (n.pads.size() < 2) continue;
        double x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
        for (int p : n.pads) x0 = min(x0, pads[p].c.x), x1 = max(x1, pads[p].c.x), y0 = min(y0, pads[p].c.y), y1 = max(y1, pads[p].c.y);
        n.span = n.plane ? 0 : x1 - x0 + y1 - y0; order.push_back(i);
    }
    sort(order.begin(), order.end(), [](int a, int b) { return nets[a].span < nets[b].span; });
    vector<int> todo = order; vector<int> failed(nets.size(), 0); int best = 1 << 30;
    for (int it = 1; it <= iterations; it++) {
        for (int n : todo) failed[n] = route(n);
        int bad = 0, fail = 0; vector<int> next; string who;
        for (int n : order) {
            int c = conflicts(n, true); bad += c; fail += failed[n];
            if (c || failed[n]) next.push_back(n), who += " " + nets[n].name + spot(n);
        }
        if (it % 5 == 0 || next.empty()) fprintf(stderr, "%d: %zu nets in conflict, %d cells, %d failed, pressure %.2f%s\n", it, next.size(), bad, fail, pressure, next.size() < 16 ? who.c_str() : "");
        if (bad + 1000 * fail < best) best = bad + 1000 * fail, save(argv[2]);
        if (next.empty()) { polish(order, atoi(argv[5]), rng); stitch(2); save(argv[2]); return 0; }
        pressure = min(pressure * 1.2f, 100.f);
        shuffle(next.begin(), next.end(), rng);
        todo = next;
    }
    return 1;
}
