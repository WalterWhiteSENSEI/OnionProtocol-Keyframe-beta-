// C++14. Each request shares one torso translation among both arms and both
// planted legs. Units are caller world units, angles in degrees. No engine ABI.
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <sstream>

namespace kk {
struct V {
    double x,y,z;
    V operator+(V v) const { return {x+v.x,y+v.y,z+v.z}; }
    V operator-(V v) const { return {x-v.x,y-v.y,z-v.z}; }
    V operator*(double a) const { return {x*a,y*a,z*a}; }
    double dot(V v) const { return x*v.x+y*v.y+z*v.z; }
    double norm() const { return std::sqrt(dot(*this)); }
};
std::istream &operator>>(std::istream &s,V &v) { return s>>v.x>>v.y>>v.z; }
std::ostream &operator<<(std::ostream &s,V v) { return s<<v.x<<' '<<v.y<<' '<<v.z; }
using Pose=std::array<V,13>;
constexpr int roots[]={1,4,7,10};
double clip(double x,double lo,double hi) { return std::max(lo,std::min(hi,x)); }
V direction(V v,V fallback) {
    double d=v.norm();
    return d>1e-10 ? v*(1/d) : fallback;
}
V yaw(V v,double deg) {
    double a=deg*3.141592653589793/180, c=std::cos(a), s=std::sin(a);
    return {v.x*c+v.z*s,v.y,-v.x*s+v.z*c};
}
struct Chain {
    double a,b;
    V axis;
    Chain(const Pose &p,int r) : a((p[r+1]-p[r]).norm()), b((p[r+2]-p[r+1]).norm()),
                                axis(direction(p[r+2]-p[r],{0,-1,0})) {
        if(!(a>1e-6 && b>1e-6 && a+b<1000)) throw std::domain_error("invalid length");
    }
    double length() const {return a+b;}
    V reachable(V d) const {
        return direction(d,axis)*clip(d.norm(),std::abs(a-b)+1e-8,a+b);
    }
    // Cosine rule in the plane spanned by the target axis and the bend pole.
    V joint(V end,V pole) const {
        double dist=end.norm();
        V axis2=direction(end,axis);
        V perp=pole-axis2*axis2.dot(pole);
        if(perp.norm()<1e-9) {
            V ref=std::abs(axis2.y)<0.8?V{0,1,0}:V{1,0,0};
            perp=ref-axis2*axis2.dot(ref);
        }
        double along=(dist*dist+(a-b)*(a+b))/(2*dist);
        return axis2*along+direction(perp,{1,0,0})*std::sqrt(std::max(0.,a*a-along*along));
    }
};
struct Request {
    V left,right;  // wrist goal relative to initial shoulder, in lengths of that arm
    double turn,drop; // desired upper body yaw and pelvis descent in mean leg lengths
};
struct Result {
    Pose pose;
    double arm_gap,leg_gap,raw_gap;
};
Result solve(const Pose &p,const Request &q,double fraction) {
    if(!(q.left.norm()<=4 && q.right.norm()<=4 && std::abs(q.turn)<=60 &&
         q.drop>=0 && q.drop<=0.40 && fraction>=0 && fraction<=1))
        throw std::domain_error("invalid request");
    const double leg=(Chain(p,7).length()+Chain(p,10).length())*.5;
    Pose origin=p, aim=p;
    V preferred={0,-leg*q.drop*fraction,0};
    for(int i:{1,4}) {
        origin[i]=p[0]+yaw(p[i]-p[0],q.turn*fraction);
        V goal=p[i]+(i==1?q.left:q.right)*Chain(p,i).length();
        aim[i+2]=p[i+2]+(goal-p[i+2])*fraction;
    }
    // Project pelvis translations to the four radial shells. Keep the
    // original feet as hard anchors and limit torso travel even if unreachable.
    V move=preferred;
    double raw=0;
    for(int i:{1,4}) {
        V d=aim[i+2]-origin[i]-move;
        raw=std::max(raw,(d-Chain(p,i).reachable(d)).norm());
    }
    // Retain the best feasible iterate, including the requested descent and
    // the stationary pelvis. Opposing wrist goals may never intersect.
    double best_error=1e30, best_deviation=1e30;
    V chosen={0,0,0};
    auto retain=[&](V candidate) {
        double worst=0;
        for(int i:roots) {
            V d=aim[i+2]-origin[i]-candidate;
            double residual=(d-Chain(p,i).reachable(d)).norm();
            if(i>=7 && residual>1e-8*leg) return;
            if(i<7) worst=std::max(worst,residual);
        }
        double deviation=(candidate-preferred).norm();
        const double tie=1e-9*leg;
        if(worst<best_error-tie || (std::abs(worst-best_error)<=tie && deviation<best_deviation)) {
            best_error=worst;
            best_deviation=deviation;
            chosen=candidate;
        }
    };
    retain(preferred);
    retain({0,0,0});
    for(int iter=0;iter<64;iter++) {
        V old=move;
        for(int i:roots) {
            V d=aim[i+2]-origin[i]-move;
            move=move+(d-Chain(p,i).reachable(d))*(i<7?.55:1.);
            move={clip(move.x,-.16*leg,.16*leg),clip(move.y,-.42*leg,0.),
                  clip(move.z,-.24*leg,.24*leg)};
        }
        retain(move);
        if((old-move).norm()<1e-10*leg) break;
    }
    if(best_error>=1e30) throw std::domain_error("no feasible stance");
    move=chosen;
    Result result={p,0,0,raw};
    result.pose[0]=p[0]+move;
    for(int i:roots) {
        Chain chain(p,i);
        V root=origin[i]+move;
        V wanted=aim[i+2]-root;
        V end=chain.reachable(wanted);
        double error=(wanted-end).norm();
        if(i<7) result.arm_gap=std::max(result.arm_gap,error);
        else result.leg_gap=std::max(result.leg_gap,error);
        V pole=i<7?yaw({i==1?-.45:.45,-1,0},q.turn*fraction):V{0,0,1};
        result.pose[i]=root;
        result.pose[i+1]=root+chain.joint(end,pole);
        result.pose[i+2]=i<7?root+end:aim[i+2];
    }
    if(result.leg_gap>1e-6*leg) throw std::domain_error("stance infeasible");
    return result;
}
} // namespace kk

int main() {
    using namespace kk;
    try {
        Pose pose;
        for(auto &v:pose) if(!(std::cin>>v) || !(v.norm()<1e5)) return 2;
        std::cout<<std::setprecision(16);
        std::string line;
        std::getline(std::cin,line);
        if(line.find_first_not_of(" \r\t")!=std::string::npos) return 3;
        int n=0;
        while(std::getline(std::cin,line)) {
            std::istringstream row(line);
            Request request;
            std::string id,extra;
            if(!(row>>id>>request.left>>request.right>>request.turn>>request.drop) ||
               (row>>extra) || id.size()>80) return 4;
            std::cout<<id;
            for(double t:{.50,1.,.65}) {
                auto r=solve(pose,request,t);
                std::cout<<' '<<r.raw_gap<<' '<<r.arm_gap<<' '<<r.leg_gap;
                for(int i=0;i<13;i++) std::cout<<' '<<r.pose[i]-pose[i];
            }
            std::cout<<'\n';
            ++n;
        }
        return n>0 && std::cin.eof()?0:5;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n';
        return 6;
    }
}
