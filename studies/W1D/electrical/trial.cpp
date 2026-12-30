// Deterministic three-layer grid router, dimensions in 0.1 mm units.
// Only pads present in the partial layout participate. No fabrication exports.
#include <algorithm>
#include <array>
#include <cmath>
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
                if(d<gap)mark(fixed_mask.trace[idx(a,b)+S*face],n);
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

int search(int n,int target,const vector<int>& tree,bool plane,bool through=false){
    ++attempt;
    priority_queue<array<int,3>> queue;
    auto add=[&](int v,int d,int from){
        // Finalize each point once. Otherwise the weighted heuristic can
        // keep revisiting dead ends until the search budget is exhausted.
        if(seen[v]==-attempt||(seen[v]==attempt&&cost[v]<=d))return;
        seen[v]=attempt;
        cost[v]=d;
        parent[v]=from;
        queue.push({-d-(plane?0:distance(through?v%S:v,target)*3/2),-d,v});
    };
    if(plane)add(target,0,-1);
    else for(int p:tree)add(p,0,-1);
    int visits=0;
    while(!queue.empty()&&++visits<160000){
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
            if(conflict(fixed_mask.trace[v],n)||conflict(active.trace[v],n))continue;
            int turn=parent[p]>=0 && p-parent[p]!=delta?20:0;
            int step=(abs(delta)==W||abs(delta)==1)?10:14;
            add(v,d+step+turn,p);
        }
        if(!plane&&drill&&!conflict(active.via[i],n)&&nets[n].name!="XL1"&&
           nets[n].name!="XL2"&&nets[n].name!="PHOTO"){
            for(int z=0;z<3;z++)if(z!=layer(p))add(i+z*S,d+205+(z==2?50:0),p);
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

void route(int n,size_t leave=0){
    auto& net=nets[n];
    auto& todo=net.terminals;
    bool plane=net.name=="GND"||net.name=="V3";
    auto& tree=net.tree;
    bool first=net.name=="RESET" || net.name=="DISP" || net.name=="MAGREF" ||
               net.name=="MOTION_IRQ" || net.name=="NFC1" || net.name=="NFC2" || net.name=="SENS";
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
        if(p<0){
            cerr<<net.name<<" cannot reach "<<x(target)<<","<<y(target)<<"\n";
            continue;
        }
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
    static const map<string,Pair> lcd={
        {"LCD_SCLK",{idx(-22,-26),idx(-109,9)}},
        {"LCD_SI",  {idx(-22,-19),idx(-102,12)}},
        {"LCD_SCS", {idx(-22,-12),idx(-96,9)}},
        {"LCD_VCOM",{idx(-22,-5), idx(-89,9)}}
    };
    auto& net=nets[n];
    auto row=lcd.find(net.name);
    if(row!=lcd.end()){
        if(net.terminals.size()!=3)throw invalid_argument("unexpected LCD terminal count");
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

void emit(){
    for(const auto& net:nets){
        for(int p:net.holes){
            // A launch which ended up routed on one face needs no drill.
            int mask=0;
            for(const auto& path:net.paths)for(int q:path)if(q%S==p)mask|=1<<layer(q);
            if(net.name=="GND"||net.name=="V3"||(mask&(mask-1)))cout<<net.name<<" V "<<x(p)<<" "<<y(p)<<"\n";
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

int run(){
    obstacles();
    vector<int> order;
    for(int i=1;i<int(nets.size());i++)if(nets[i].terminals.size()>1)order.push_back(i);
    stable_sort(order.begin(),order.end(),[](int a,int b){return nets[a].priority()<nets[b].priority();});
    for(int n:order)if(nets[n].name=="V3")bypass(n);
    for(int n:order)launch(n);
    for(int n:order)route(n);
    for(int n:order)if(nets[n].name=="V3")bridge(n);
    emit();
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
