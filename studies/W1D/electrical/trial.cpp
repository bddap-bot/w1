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
           name=="MOTION_SCL"||name=="MOTION_SDA")return 1;
        if(name=="MOTION_IRQ"||name=="MAGREF"||name=="RGB_G"||name=="RGB_R"||
           name=="VMON"||name=="V3"||name=="MOTION_INT")return 2;
        if(name=="GND")return 3;
        if(name=="DISP"||name=="GREEN_K")return 4;
        if(name=="SWDIO")return 5;
        if(name=="RESET"||name=="LCD_DISP"||name=="RED_K")return 6;
        if(name=="BLUE_K"||name=="SCL_SW"||name=="SDA_SW"||name=="SWDCLK"||name=="AUX5")return 7;
        if(name.find("AUX")==0)return 9;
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

int search(int n,int target,const vector<int>& tree,bool plane){
    ++attempt;
    priority_queue<array<int,3>> queue;
    auto add=[&](int v,int d,int from){
        if(seen[v]==attempt&&cost[v]<=d)return;
        seen[v]=attempt;
        cost[v]=d;
        parent[v]=from;
        queue.push({-d-(plane?0:distance(v,target)*3/2),-d,v});
    };
    if(plane)add(target,0,-1);
    else for(int p:tree)add(p,0,-1);
    int visits=0;
    while(!queue.empty()&&++visits<160000){
        auto [score,dc,p]=queue.top();
        queue.pop();
        int d=-dc;
        if(cost[p]!=d)continue;
        int i=p%S;
        bool drill=!fixed_mask.via[i] && active.via[i]!=-1;
        if(plane){
            if(connected[p]==n||(drill&&!conflict(active.via[i],n)))return p;
        }else if(p==target)return p;
        for(int delta:move_by){
            int v=p+delta;
            if(conflict(fixed_mask.trace[v],n)||conflict(active.trace[v],n))continue;
            int turn=parent[p]>=0 && p-parent[p]!=delta?20:0;
            int step=(abs(delta)==W||abs(delta)==1)?10:14;
            add(v,d+step+turn,p);
        }
        if(!plane&&drill&&!conflict(active.via[i],n)&&nets[n].name!="XL1"&&nets[n].name!="XL2"){
            for(int z=0;z<3;z++)if(z!=layer(p))add(i+z*S,d+205+(z==2?50:0),p);
        }
    }
    return -1;
}

void route(int n,int escape_y=0){
    auto& net=nets[n];
    auto& todo=net.terminals;
    bool plane=net.name=="GND"||net.name=="V3";
    auto& tree=net.tree;
    auto via=[&](int p){
        net.holes.push_back(p%S);
        stamp(p,n,true);
        tree.push_back(p%S);
        tree.push_back(p%S+S);
        tree.push_back(p%S+2*S);
    };
    bool first=net.name=="RESET" || net.name=="DISP" || net.name=="MAGREF"
               || net.name=="MOTION_IRQ" || net.name=="NFC1" || net.name=="NFC2";
    if(escape_y){
        // A 0.7 mm pitch row fits between J1 and the four pull-downs.
        // Pre-connect both short stubs before routing across the board.
        if(todo.size()!=3)throw invalid_argument("unexpected LCD terminal count");
        int p=idx(-22,escape_y);
        if(fixed_mask.via[p] || conflict(active.via[p],n)) throw invalid_argument("J1 escape via blocked");
        via(p);
    }
    if(tree.empty()&&!plane && !first){
        tree.push_back(todo.back());todo.pop_back();
    }else if(tree.empty()&&!plane){
        tree.push_back(todo.front());
        todo.erase(todo.begin());
    }
    while(todo.size()>(escape_y?1u:0u)){
        auto best=todo.begin();
        int minimum=100000;
        if(!plane)for(auto pos=todo.begin();pos!=todo.end();pos++)
            for(int p:tree)if(distance(*pos,p)<minimum){
                best=pos;
                minimum=distance(*pos,p);
            }
        int target=*best;
        todo.erase(best);
        int p=search(n,target,tree,plane);
        if(p<0){
            cerr<<net.name<<" cannot reach "<<x(target)<<","<<y(target)<<"\n";
            continue;
        }
        if(plane&&connected[p]!=n)via(p);
        vector<int> path;
        while(p>=0){
            path.push_back(p);
            tree.push_back(p);
            if(parent[p]>=0&&layer(p)!=layer(parent[p]))via(p);
            p=parent[p];
        }
        for(int v:path){ stamp(v,n,false); connected[v]=n; }
        net.paths.push_back(path);
    }
}

void emit(){
    for(const auto& net:nets){
        for(int p:net.holes)cout<<net.name<<" V "<<x(p)<<" "<<y(p)<<"\n";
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
    const map<string,int> lcd={{"LCD_SCLK",-26},{"LCD_SI",-19},{"LCD_SCS",-12},{"LCD_VCOM",-5}};
    for(int n:order){
        auto row=lcd.find(nets[n].name);
        if(row!=lcd.end())route(n,row->second);
    }
    for(int n:order)route(n);
    emit();
    return 0;
}
}

int main(){return run();}
