// Deterministic three-layer grid router, dimensions in 0.1 mm units.
// Only pads present in the partial layout participate. No fabrication exports.
#include <algorithm>
#include <array>
#include <cmath>
#include <deque>
#include <iostream>
#include <map>
#include <stdexcept>
#include <queue>
#include <string>
#include <utility>
#include <vector>

namespace {
using namespace std;
constexpr int W=460, S=W*320;
const int move_by[]={1,-1,W,-W,W+1,W-1,1-W,-1-W};
int idx(int x,int y) {return x+230+W*(y+160);}
int x(int p){return p%W-230;}
int y(int p){return p%S/W-160;}
int layer(int p){return p/S;}
int distance(int a,int b){
    int dx=abs(x(a)-x(b)),dy=abs(y(a)-y(b));
    return 10*max(dx,dy)+4*min(dx,dy)+200*(layer(a)!=layer(b));
}
void mark(int& a,int net){if(!a)a=net; else if(a!=net)a=-1;}
bool conflict(int a,int net){return a && a!=net;}
struct Mask {int trace[3*S],via[S];} fixed_mask,active;
int connected[3*S],cost[3*S],parent[3*S],seen[3*S],attempt;
struct Net {
    string name;
    vector<int> terminals,holes,tree;
    vector<vector<int>> paths;
    // The two LCD launch traces and crystal pairs need the clearest exits.
    // Route the other inner module pads before dropping the power vias.
    int priority() const {
        if(name=="PHOTO")return 0;
        if(name=="CC1"||name=="CC2")return -2;
        if(name=="VBUS"||name=="UV"||name=="OV"||name=="VSAFE"||name=="ILIM"||name=="DVDT")return -1;
        if(name=="XL1"||name=="XL2"||name=="LCD_SCLK"||name=="LCD_SI")return 0;
        if(name=="LCD_SCS"||name=="LCD_VCOM"||name=="AUX2"||name=="AUX3"||
           name=="AUX4"||name=="AUX5"||
           name=="MOTION_SCL"||name=="MOTION_SDA")return 1;
        if(name=="MOTION_IRQ"||name=="MAGREF"||name=="RGB_G"||name=="RGB_R"||
           name=="VMON"||name=="V3"||name=="MOTION_INT"||name=="MIC_DATA"||name=="SENS_SDA")return 2;
        if(name=="GND"||name=="NFC1")return 3;
        if(name=="DISP"||name=="GREEN_K")return 4;
        if(name=="SWDIO"||name=="AUX1"||name=="CLK_SW"||name=="SD_SW")return 5;
        if(name=="RESET"||name=="LCD_DISP"||name=="RED_K"||name=="NFC2"||name=="SENS"||name=="KEY1")return 6;
        if(name=="BLUE_K"||name=="SCL_SW"||name=="SDA_SW"||name=="SWDCLK"||name=="IR_RAW"||name=="IR_TX")return 7;
        if(name=="AUX6")return 9;
        return 8;
    }
};
vector<Net> nets(1);

void obstacles(){
    for(int p=0;p<S;p++){
        if(abs(x(p))>212||y(p)<-106||y(p)>141||abs(x(p))+abs(y(p))>344)
            fixed_mask.trace[p]=fixed_mask.trace[p+S]=fixed_mask.trace[p+2*S]=fixed_mask.via[p]=-1;
        if(y(p)>140||abs(x(p))+abs(y(p))>343)fixed_mask.via[p]=-1;
    }
    map<string,int> ids;
    string name;
    int face;
    double cx,cy,w,h,gap,vgap;
    while(cin>>name>>face>>cx>>cy>>w>>h>>gap>>vgap){
        if(face<0 || face>2 || !isfinite(cx) || !isfinite(cy) || !(w>0) || !(h>0)
           || !(abs(cx)+w/2<=22) || !(abs(cy)+h/2<=15))
            throw invalid_argument("land or obstacle outside D2 grid");
        int n=-1;
        if(name!="-"){
            if(!ids.count(name)){
                ids[name]=nets.size();
                nets.push_back({name,{},{},{},{}});
            }
            n=ids[name];
            nets[n].terminals.push_back(idx(lround(10*cx),lround(10*cy))+S*face);
        }
        for(int a=floor(10*cx-5*w-7);a<=ceil(10*cx+5*w+7);a++)
            for(int b=floor(10*cy-5*h-7);b<=ceil(10*cy+5*h+7);b++){
                double d=hypot(max(0.,abs(.1*a-cx)-.5*w),max(0.,abs(.1*b-cy)-.5*h));
                if(d+1e-9<gap)mark(fixed_mask.trace[idx(a,b)+S*face],n);
                if(d<vgap)fixed_mask.via[idx(a,b)]=-1;
            }
    }
}

void stamp(int p,int net,bool drill){
    for(int u=-6;u<=6;u++)for(int v=-6;v<=6;v++){
        int r=u*u+v*v,j=p%S+u+W*v;
        if(drill){
            if(r<40)active.via[j]=-1;
            if(r<21)for(int face=0;face<3;face++)mark(active.trace[j+face*S],net);
        }else{
            if(r<8)mark(active.trace[j+layer(p)*S],net);
            if(r<21)mark(active.via[j],net);
        }
    }
}

// A soft obstacle is occupied only by a movable route. A recorded
// conflict increases the local cost for subsequent repairs.
Mask soft,history;
bool repairing;
int trace_tax,via_tax;
int search(int n,int target,const vector<int>& tree,bool plane,bool through=false){
    ++attempt;
    const bool coil=nets[n].name=="NFC1"||nets[n].name=="NFC2";
    priority_queue<array<int,3>> queue;
    auto add=[&](int v,int d,int from){
        // Finalize each point once. Otherwise the weighted heuristic can
        // keep revisiting dead ends until the search budget is exhausted.
        if(seen[v]==-attempt||(seen[v]==attempt&&cost[v]<=d))return;
        seen[v]=attempt;
        cost[v]=d;
        parent[v]=from;
        queue.push({-d-(plane?0:distance(through?v%S:v,target)*6/5),-d,v});
    };
    if(plane)add(target,0,-1);
    else for(int p:tree)add(p,0,-1);
    int visits=0;
    while(!queue.empty()&&++visits<(repairing?1200000:160000)){
        auto [score,dc,p]=queue.top();
        queue.pop();
        int d=-dc;
        if(cost[p]!=d)continue;
        seen[p]=-attempt;
        int i=p%S;
        bool drill=!fixed_mask.via[i] && active.via[i]!=-1;
        if(plane){
            if(connected[p]==n||(drill&&!conflict(active.via[i],n)))return p;
        }else if((through?p%S:p)==target)return p;
        for(int delta:move_by){
            int v=p+delta;
            // Keep other B.Cu nets out of the coil envelope, including
            // the reset and eFuse returns. Recheck real segments in traces.py.
            if(!coil&&layer(v)==0&&x(v)>=-195&&x(v)<=-149&&y(v)>=109)continue;
            if(conflict(fixed_mask.trace[v],n)||conflict(active.trace[v],n))continue;
            int turn=parent[p]>=0 && p-parent[p]!=delta?12:0;
            int step=(abs(delta)==W||abs(delta)==1)?10:14;
            int tax=repairing?history.trace[v]+(soft.trace[v]?trace_tax:0):0;
            add(v,d+step+turn+tax,p);
        }
        if(!plane&&drill&&!conflict(active.via[i],n)&&nets[n].name!="XL1"&&
           nets[n].name!="XL2"&&nets[n].name!="PHOTO"){
            int tax=repairing?history.via[i]+(soft.via[i]?via_tax:0):0;
            for(int z=0;z<3;z++)if(z!=layer(p))add(i+z*S,d+205+(z==2?50:0)+tax,p);
        }
    }
    return -1;
}

void via(int n,int p){
    if(fixed_mask.via[p%S] || conflict(active.via[p%S],n))
        throw invalid_argument(nets[n].name+" via blocked");
    nets[n].holes.push_back(p%S);
    stamp(p,n,true);
    for(int z=0;z<3;z++)nets[n].tree.push_back(p%S+z*S);
}

void record(int n,int p,bool bypass=false){
    if(p<0)throw invalid_argument(nets[n].name+" path unavailable");
    auto& net=nets[n];
    vector<int> path;
    while(p>=0){
        if(bypass&&p>=S)throw invalid_argument("U1 bypass requires vias");
        path.push_back(p);
        net.tree.push_back(p);
        // The local bypass is already wired but still needs a plane
        // connection. Stop at the join instead of overlapping that trace.
        if(!bypass&&connected[p]==-n)break;
        if(parent[p]>=0&&layer(p)!=layer(parent[p]))via(n,p);
        p=parent[p];
    }
    for(int v:path){
        stamp(v,n,false);
        connected[v]=bypass?-n:n;
    }
    net.paths.push_back(std::move(path));
}

struct Blocked:runtime_error {using runtime_error::runtime_error;};
void route(int n,size_t leave=0){
    auto& net=nets[n];
    auto& todo=net.terminals;
    bool plane=net.name=="GND"||net.name=="V3";
    auto& tree=net.tree;
    bool first=net.name=="RESET" || net.name=="DISP" || net.name=="MAGREF" ||
               net.name=="MOTION_IRQ" || net.name=="SENS";
    if(tree.empty()&&!plane){
        auto source=first?todo.begin():todo.end()-1;
        tree.push_back(*source);
        todo.erase(source);
    }
    while(todo.size()>leave){
        auto best=todo.begin();
        int minimum=100000;
        if(!plane)for(auto pos=todo.begin();pos!=todo.end();pos++)
            for(int p:tree)if(distance(*pos,p)<minimum){
                best=pos;
                minimum=distance(*pos,p);
            }
        int target=*best;
        todo.erase(best);
        bool through=find(net.holes.begin(),net.holes.end(),target)!=net.holes.end();
        int p=search(n,target,tree,plane,through);
        if(p<0)throw Blocked(net.name+" cannot reach "+to_string(x(target))+","+to_string(y(target)));
        if(plane&&connected[p]!=n)via(n,p);
        record(n,p);
    }
}

// Join both U1 supplies and C2/C1 on the rear before display traces
// can cut across the bypass. The first pad still gets its plane via.
void bypass(int n){
    auto& net=nets[n];
    int supply=idx(-84,2);
    if(net.terminals.front()!=supply)throw invalid_argument("U1 supply moved");
    net.tree.push_back(supply);
    for(int t:{idx(-76,2),idx(-83,15),idx(-70,19)}){
        auto it=find(net.terminals.begin(),net.terminals.end(),t);
        if(it==net.terminals.end())throw invalid_argument("U1 bypass lands moved");
        net.terminals.erase(it);
        record(n,search(n,t,net.tree,false),true);
    }
}

void launch(int n){
    // The J1 end has a 0.7 mm row between the connector and pull-downs.
    // Use a staggered row at U1 to fit below the crystal and C2.
    struct Pair {int connector,module;};
    // Two independent NFC launches keep both feeds from fighting for
    // the one narrow passage between U16, L1 and the USB network.
    static const map<string,Pair> pairs={
        {"NFC1",{idx(-144,118),idx(-69,-92)}},
        {"NFC2",{idx(-144,111),idx(-69,-100)}},
        {"LCD_SCLK",{idx(-22,-26),idx(-114,9)}},
        {"LCD_SI",  {idx(-22,-19),idx(-102,9)}},
        {"LCD_SCS", {idx(-22,-12),idx(-97,15)}},
        {"LCD_VCOM",{idx(-22,-5), idx(-92,9)}}
    };
    auto& net=nets[n];
    auto row=pairs.find(net.name);
    if(row!=pairs.end()){
        if(net.terminals.size()!=3)throw invalid_argument("unexpected paired launch terminal count");
        auto [connector,module]=row->second;
        via(n,connector);
        route(n,1);
        vector<int> connector_tree;
        connector_tree.swap(net.tree);
        via(n,module);
        route(n);
        // Join the two independent launches later, on any available layer.
        connector_tree.swap(net.tree);
        net.terminals.push_back(module);
        return;
    }
    // Escape both inner rows and the crowded microphone and enable
    // pins at U1. The grid rounds pad centres to the nearest 0.1 mm.
    int t=net.terminals.front();
    if(net.name=="MIC_CLK")via(n,idx(-54,-50));
    else if(net.name=="MIC_DATA")via(n,idx(-46,-64));
    else if(net.name=="IR_EN")via(n,idx(-130,-60));
    else if(net.name=="SENS_EN")via(n,idx(-153,-64));
    else if(net.name=="KEY1")via(n,idx(-153,-88));
    else if(net.name=="KEY2")via(n,idx(-153,-72));
    else if(net.name=="KEY3")via(n,idx(-130,-68));
    else if(y(t)==-7&&x(t)>=-120&&x(t)<=-80)via(n,idx(x(t),-14));
    else if(x(t)==-62&&y(t)>=-76&&y(t)<=-20)via(n,idx(-69,y(t)));
    else return;
    route(n,net.terminals.size()-1);
}

// Conservative raster of the space left for V3 on In2. Allow the zone's
// 0.15 mm gap, 0.075 mm half-neck and a little extra for grid sampling.
// KiCad verifies the real refill independently.
void bridge(int n){
    vector<int> region(S);
    // Subtract the NFC coil cutout as well as board and slot margins.
    for(int p=0;p<S;p++)
        if(fixed_mask.trace[p+2*S] || (x(p)>=-197&&x(p)<=-147&&y(p)>=103))region[p]=-1;
    auto block=[&](int p,int radius){
        for(int a=-radius;a<=radius;a++)for(int b=-radius;b<=radius;b++)
            if(a*a+b*b<=radius*radius)region[p%S+a+b*W]=-1;
    };
    for(int m=1;m<int(nets.size());++m)if(n!=m){
        for(int p:nets[m].holes)block(p,5);
        for(const auto& path:nets[m].paths)
            for(int p:path)if(layer(p)==2)block(p,4);
    }
    auto& net=nets[n];
    vector<int> todo=net.holes;
    if(todo.empty())throw invalid_argument("V3 plane has no vias");
    for(int h:todo)if(region[h]<=0){
        vector<int> stack={h};
        region[h]=h;
        while(!stack.empty()){
            int p=stack.back();
            stack.pop_back();
            for(int d:{1,-1,W,-W})if(!region[p+d]){
                region[p+d]=h;
                stack.push_back(p+d);
            }
        }
    }
    // Attach each island to the growing tree at the nearest via pair.
    vector<int> tree;
    int start=todo.front();
    while(!todo.empty()){
        vector<int> rest;
        for(int h:todo)if(region[h]==region[start]){
            for(int face=0;face<3;++face)tree.push_back(h+face*S);
        }else rest.push_back(h);
        todo.swap(rest);
        if(todo.empty())break;
        int best=100000;
        for(int h:todo)for(int p:tree)if(distance(h,p)<best){
            best=distance(h,p);
            start=h;
        }
        record(n,search(n,start,tree,false,true));
    }
}

void emit(const vector<Net>& original){
    for(size_t i=1;i<nets.size();++i){
        auto& net=nets[i];
        // If a route reached the branch before its proposed launch via,
        // cut the unused tail back to the nearest junction or pad.
        map<int,int> uses;
        for(const auto& path:net.paths)for(int v:path)++uses[v];
        for(int v:original[i].terminals)++uses[v];
        for(int p:net.holes){
            // A launch which ended up routed on one face needs no drill.
            int mask=0;
            for(const auto& path:net.paths)for(int q:path)if(q%S==p)mask|=1<<layer(q);
            if(net.name=="GND"||net.name=="V3"||(mask&(mask-1))){
                cout<<net.name<<" V "<<x(p)<<" "<<y(p)<<"\n";
            }else{
                for(auto& path:net.paths)if(!path.empty()&&path.back()%S==p)
                    while(path.size()>1&&uses[path.back()]==1)path.pop_back();
            }
        }
        for(const auto& path:net.paths){
            for(size_t j=0;j+1<path.size();){
                int a=path[j],d=path[j+1]-a;
                if(abs(d)>=S){++j;continue;}
                while(j+1<path.size()&&path[j+1]-path[j]==d)++j;
                int b=path[j];
                cout<<net.name<<(a<S?" B ":a<2*S?" F ":" In2 ")<<x(a)<<" "<<y(a)<<" "<<x(b)<<" "<<y(b)<<"\n";
            }
        }
    }
}

// Visit only copper added since the fixed, paired launches.
template<class F>
void route_points(const Net& net,const Net& start,F visit){
    for(size_t i=start.holes.size();i<net.holes.size();++i)visit(net.holes[i],true);
    for(size_t i=start.paths.size();i<net.paths.size();++i)
        for(int p:net.paths[i])visit(p,false);
}
void negotiate(const vector<int>& order){
    auto launches=nets;
    int power=0;
    static Mask locked;
    locked=active;
    deque<int> todo;
    vector<int> movable;
    for(int n:order){
        auto& net=nets[n];
        if(net.name=="V3")power=n;
        try{route(n);}
        catch(const Blocked&){
            if(net.name=="GND"||net.name=="V3")throw;
            net=launches[n];
            // An incomplete branch must not leave phantom obstacles.
            active=locked;
            for(int m:order)
                route_points(nets[m],launches[m],[&](int v,bool hole){stamp(v,m,hole);});
            todo.push_back(n);
            movable.push_back(n);
            continue;
        }
        // Preserve the direct LED cathode escape at D2 before the power
        // plane bridges consume the last passage beside Q3.
        if(net.priority()>0&&net.name!="GND"&&net.name!="V3"&&net.name!="IR_K")
            movable.push_back(n);
    }
    active=locked;
    for(int n:order)if(find(movable.begin(),movable.end(),n)==movable.end())
        route_points(nets[n],launches[n],[&](int v,bool hole){stamp(v,n,hole);});
    locked=active;
    if(power)launches[power]=nets[power];
    repairing=true;
    // Cost units are tenths of a grid step. Escalate crossing penalties
    // and remember nearby congestion to discourage two-net oscillations.
    vector<bool> pending(nets.size());
    for(int m:todo)pending[m]=true;
    constexpr int step=220;
    auto punish=[&](int p,bool via){
        int &point=via?history.via[p]:history.trace[p];
        point+=via?6*step:step;
        for(int d:move_by)(via?history.via[p+d]:history.trace[p+d])+=via?2*step:step/3;
    };
    for(int count=0;!todo.empty()||power;++count){
        int n=power;
        if(!todo.empty()){
            n=todo.front();
            todo.pop_front();
        }
        trace_tax=560+13*count;
        via_tax=2600+65*count;
        pending[n]=false;
        nets[n]=launches[n];
        if(count>=380)throw Blocked("negotiation limit at "+nets[n].name);
        // Search against the hard mask, paying for each movable conflict.
        active={};
        for(int m:movable)if(m!=n)
            route_points(nets[m],launches[m],[&](int v,bool hole){stamp(v,m,hole);});
        soft=active;
        active=locked;
        if(power&&n!=power)
            route_points(nets[power],launches[power],[&](int v,bool hole){stamp(v,power,hole);});
        if(n==power)bridge(n);
        else route(n);
        // Save the new copper as an exclusion mask. Re-queue every
        // displaced net, preserving each manually placed launch. Until
        // its turn, its previous path still counts toward congestion.
        active={};
        route_points(nets[n],launches[n],[&](int v,bool hole){
            stamp(v,n,hole);
            if(hole?soft.via[v]:soft.trace[v])
                punish(v,hole);
        });
        for(int m:movable)if(n!=m&&!pending[m]){
            bool hit=false;
            route_points(nets[m],launches[m],[&](int v,bool hole){
                if(hole?active.via[v]:active.trace[v]){
                    hit=true;
                    punish(v,hole);
                }
            });
            if(hit){
                pending[m]=true;
                todo.push_back(m);
            }
        }
        if(n==power&&todo.empty())break;
    }
    // Verify the repaired nets and power bridges against the strict mask.
    repairing=false;
    active=locked;
    if(power)movable.push_back(power);
    for(int n:movable)
        route_points(nets[n],launches[n],[&](int v,bool hole){
            if(conflict(hole?active.via[v]:active.trace[v],n))
                throw Blocked("unresolved conflict at "+nets[n].name);
            stamp(v,n,hole);
        });
}

int run(){
    obstacles();
    const auto original=nets;
    vector<int> order;
    for(int i=1;i<int(nets.size());i++)if(nets[i].terminals.size()>1)order.push_back(i);
    stable_sort(order.begin(),order.end(),[](int a,int b){return nets[a].priority()<nets[b].priority();});
    for(int n:order)if(nets[n].name=="V3")bypass(n);
    // Reserve the ground returns and converter output before the module
    // launches can obstruct them. A second land can share a short branch.
    for(int n:order){
        auto& net=nets[n];
        auto escape=[&](int hole,int target,int next=-1){
            via(n,hole);
            for(int p:{target,next})if(p>=0){
                auto it=find(net.terminals.begin(),net.terminals.end(),p);
                if(it==net.terminals.end())throw invalid_argument(net.name+" fanout land moved");
                net.terminals.erase(it);
                record(n,search(n,p,{hole},false));
                hole=p;
            }
        };
        if(net.name=="GND"){
            escape(idx(-47,-48),idx(-39,-56));
            escape(idx(-151,-12),idx(-157,-9));
            escape(idx(27,-61),idx(38,-73));
            escape(idx(26,-84),idx(18,-75));
            escape(idx(-9,-42),idx(-7,-70));
            escape(idx(-60,-5),idx(-52,2),idx(-40,-29));
        }
        if(net.name=="V3")escape(idx(-51,58),idx(-51,67));
    }
    for(int n:order)launch(n);
    negotiate(order);
    emit(original);
    return 0;
}
}

int main(){
    try {
        return run();
    } catch(const std::exception& error) {
        std::cerr<<error.what()<<"\n";
        return 1;
    }
}
