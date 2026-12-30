// Grid maze router for the W1C pin file. Units 0.1 mm.
#include <bits/stdc++.h>
using namespace std;
const int W=520,H=500,S=W*H,N=S*3;
int gx(int i){return i%W-150;} int gy(int i){return i%S/W-260;}
int id(int x,int y){return x+150+W*(y+260);}
struct Pad{int n;double x,y,w,h;};
vector<Pad> pads; vector<string> names={"block"};vector<vector<int>> terms(180);
int cost[N],vcost[S],factor;int base[N],bvia[S],ban[N],bv[S],dist1[N],prev1[N],mark[N],seq,okvia[S],layerCount=3;
void paint(int &a,int n){if(a==0)a=n;else if(a!=n)a=-1;}
bool blocked(int a,int n){return a&&a!=n;}
map<int,vector<vector<int>>> traces;
map<int,vector<int>> vias;
void brush(int p,int n,bool isvia){
 int z=p/S;
 for(int x=-7;x<=7;x++)for(int y=-7;y<=7;y++){
  int r=x*x+y*y,i=p%S+x+y*W;
  if(isvia){if(r<40)bv[i]=-1;if(r<21)for(int l=0;l<3;l++)paint(ban[i+l*S],n);}
  else{if(r<=8)paint(ban[i+z*S],n);if(r<21)paint(bv[i],n);}
 }
}
int delta[]={1,-1,W,-W,W-1,W+1,-W+1,-W-1};
bool route(int n){
 auto t=terms[n];vector<int> tree;
 bool g=false;
 if(!g){tree.push_back(t.back());t.pop_back();}
 while(t.size()){
 int a=0,best=1e8;vector<int> path;
 if(!g)for(int i=0;i<(int)t.size();i++)for(int j:tree){
  int d=abs(gx(t[i])-gx(j))+abs(gy(t[i])-gy(j))+(j/S)*10;
  if(d<best){best=d;a=i;}
 }
 int target=t[a];t.erase(t.begin()+a);
 seq++;priority_queue<array<int,3>> q;
 auto add=[&](int v,int d,int from){
  if(mark[v]==seq&&dist1[v]<=d)return;
  mark[v]=seq;dist1[v]=d;prev1[v]=from;
  int x=abs(gx(v)-gx(target)),y=abs(gy(v)-gy(target));
  int h=14*max(x,y)+6*min(x,y);
  q.push({-d-(g?0:h+(v/S?150:0)),-d,v});
 };
 if(g)add(target,0,-1);else for(int p:tree)add(p,0,-1);
 int found=-1;
 while(!q.empty()){
  auto [_,dd,p]=q.top();q.pop();int d=-dd;if(d!=dist1[p])continue;
  int i=p%S;
  bool can=!blocked(bvia[i],n)&&bv[i]!=-1;
  if((!g&&p==target)||(g&&((can&&!blocked(bv[i],n)&&!vcost[i])||okvia[p]))){found=p;break;}
  for(int k=0;k<8;k++){
   int v=p+delta[k];if(blocked(base[v],n))continue;
   add(v,d+cost[v]+(blocked(ban[v],n)?factor:0)+(k<4?10:14)+(prev1[p]!=-1&&p-prev1[p]!=delta[k]?15:0),p);
  }
  if(!g&&can&&names[n]!="XL1"&&names[n]!="XL2")for(int z=0;z<layerCount;z++)if(z!=p/S)add(i+S*z,d+205+vcost[i]+(blocked(bv[i],n)?factor*7:0)+(z==2?30:0),p);
 }
 if(found<0){cerr<<names[n]<<" fail "<<gx(target)<<","<<gy(target)<<" ";return false;}
 for(int i=found;i>=0;i=prev1[i]){
  tree.push_back(i);path.push_back(i);
  if(g)okvia[i]=1;
 }
 traces[n].push_back(path);
 auto via=[&](int v){vias[n].push_back(v%S);brush(v,n,true);for(int z=0;z<layerCount;z++)tree.push_back(v%S+S*z);};
 if(g&&bv[found]!=-1&&bvia[found]!=-1)via(found);
 for(int i=1;i<(int)path.size();i++)if(path[i]/S!=path[i-1]/S)via(path[i]);
 for(int p:path)brush(p,n,false);
 }
 return true;
}
int main(int argc,char**argv){
 if(argc>1)layerCount=atoi(argv[1]);
 for(int i=0;i<S;i++){
  int x=gx(i),y=gy(i);int e=min({x+130,310-x,y+240,180-y, (x+130+y+240-30)*7/10,(310-x+y+240-10)*7/10,(x+130+180-y-20)*7/10,(310-x+180-y-10)*7/10});
  if(e<6||(abs(x)<=64&&y<=-195))for(int z=0;z<3;z++)base[i+z*S]=-1;
  if(e<8||(abs(x)<=67&&y<=-193)||(x>=-27&&x<=-3&&y>=-199&&y<=-179))bvia[i]=-1;
  if(x>=-26&&x<=-4&&y>=-197&&y<=-180)base[i]=-1;
 }
 string s;double x,y,w,h;
 while(cin>>s>>x>>y>>w>>h){
  int n=find(names.begin(),names.end(),s)-names.begin();if(n==names.size())names.push_back(s);
  x*=10;y*=10;w*=5;h*=5;
  if(s!="HOLE")terms[n].push_back(id(round(x),round(y)));
  for(int a=floor(x-w-6);a<=ceil(x+w+6);a++)for(int b=floor(y-h-6);b<=ceil(y+h+6);b++){
   double d=hypot(max(0.,abs(a-x)-w),max(0.,abs(b-y)-h));int p=id(a,b);
   if(s=="HOLE"){if(hypot(a-x,b-y)<5.5){base[p]=-1;base[p+S]=-1;}if(d<2.12)paint(base[p],find(names.begin(),names.end(),"GND")-names.begin());if(d<3.0)bvia[p]=-1;}else if(d<2.01)paint(base[p],n);
   if(d<3.87)bvia[p]=-1;
  }
 }
 vector<int> order;
 for(int i=1;i<names.size();i++)if(terms[i].size()>1)order.push_back(i);
 auto priority=[](int i){string s=names[i];if(s=="XL1"||s=="XL2")return 0;if(s=="GND")return 3;if(s=="BAT"||s=="SENS")return 2;if(s=="NFC1"||s=="NFC2")return 1;return 5;};
 stable_sort(order.begin(),order.end(),[&](int a,int b){return priority(a)<priority(b);});
 int minfail=1000;mt19937 rand(argc>2?atoi(argv[2]):12);
 for(int rep=0;rep<110;rep++){
  factor=min(750,55+rep*15);memset(ban,0,sizeof(ban));memset(bv,0,sizeof(bv));memset(okvia,0,sizeof(okvia));vector<int> f;
  for(int n:order){traces.erase(n);vias.erase(n);}
  for(auto &[n,vs]:vias)for(int i:vs)brush(i,n,true);
  for(auto &[n,paths]:traces)for(auto &path:paths)for(int p:path)brush(p,n,false);
  for(int i:order)if(!route(i))f.push_back(i);
  memset(ban,0,sizeof(ban));memset(bv,0,sizeof(bv));
  for(auto &[n,vs]:vias)for(int i:vs)brush(i,n,true);
  for(auto &[n,paths]:traces)for(auto &path:paths)for(int p:path)brush(p,n,false);
  set<int> ff;
  for(auto &[n,paths]:traces)for(auto &path:paths)for(int p:path)if(blocked(ban[p],n)){
    cost[p]+=65;ff.insert(n);
    for(int j:delta)cost[p+j]+=16;
  }
  for(auto &[n,vs]:vias)for(int i:vs)for(int z=0;z<layerCount;z++)if(blocked(ban[i+z*S],n)){vcost[i]+=230;ff.insert(n);}
  for(int i:ff){f.push_back(i);cerr<<names[i]<<" ";}
  cerr<<"pass "<<rep<<" missing "<<f.size()<<endl;
  if((int)f.size()<minfail){
   minfail=f.size();ofstream out("route.out");
   for(auto &[n,v]:vias)for(int p:v)out<<names[n]<<" V "<<gx(p)*.1<<" "<<gy(p)*.1<<"\n";
   for(auto &[n,v]:traces)for(auto &path:v){
    for(int j=0;j+1<path.size();){
     int p=path[j],d=path[j+1]-p;if(abs(d)>=S){j++;continue;}
     out<<names[n]<<" "<<p/S<<" "<<gx(p)*.1<<" "<<gy(p)*.1;
     while(j+1<path.size()&&abs(path[j+1]-path[j])<S){
      int k=path[j+1]-path[j];while(j+1<path.size()&&path[j+1]-path[j]==k)j++;
      out<<" "<<gx(path[j])*.1<<" "<<gy(path[j])*.1;
     }out<<"\n";
    }
   }
   if(!minfail)return 0;
  }
  sort(f.begin(),f.end());f.erase(unique(f.begin(),f.end()),f.end());shuffle(f.begin(),f.end(),rand);order=f;
  
 }
 return 1;
}
