// One outline drives both the SVG and the extruded silver opening loop.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <vector>

struct Point {
  double x, y;
  Point operator+(Point p) const { return {x+p.x, y+p.y}; }
  Point operator-(Point p) const { return {x-p.x, y-p.y}; }
  Point operator*(double k) const { return {x*k,y*k}; }
  double dot(Point p) const { return x*p.x+y*p.y; }
};
struct Outline {
  std::ostringstream path;
  std::vector<Point> points;
  void line(Point p) {
    path << (points.empty() ? 'M' : 'L') << p.x << ' ' << p.y;
    points.push_back(p);
  }
  void curve(Point b, Point c, Point d) {
    Point a=points.back();
    path << 'C' << b.x << ' ' << b.y << ' ' << c.x << ' ' << c.y << ' ' << d.x << ' ' << d.y;
    for (int i=1; i<=32; ++i) {
      double t=i/32., u=1-t;
      points.push_back(a*(u*u*u)+b*(3*t*u*u)+c*(3*t*t*u)+d*(t*t*t));
    }
  }
  double distance(Point p) const {
    bool inside=false;
    double best=1e6;
    Point a=points.back();
    for (auto b : points) {
      Point v=b-a, q=p-a;
      if ((a.y>p.y)!=(b.y>p.y) && q.x < v.x*q.y/v.y) inside=!inside;
      Point r=q-v*std::clamp(q.dot(v)/v.dot(v),0.,1.);
      best=std::min(best,r.dot(r));
      a=b;
    }
    return (inside ? -1 : 1)*sqrt(best);
  }
};

constexpr int width=288, density=16, grid=52*density;
double field[grid][grid];

// Interpolate the signed distance field and round the front and back edges.
double solid(double x, double y, double z) {
  double u=x*density+grid*.5, v=y*density+grid*.5;
  if (u<0 || v<0 || u>=grid-1 || v>=grid-1) return 5;
  int i=int(u),j=int(v);
  u-=i; v-=j;
  double a=(field[j][i]*(1-u)+field[j][i+1]*u)*(1-v)
           +(field[j+1][i]*(1-u)+field[j+1][i+1]*u)*v+.48;
  double b=std::abs(z)-1.9;
  return std::min(0.,std::max(a,b))+sqrt(std::max(0.,a)*std::max(0.,a)+std::max(0.,b)*std::max(0.,b))-.48;
}
double pixel(double sx, double y, double c, double s) {
  if (std::abs(y)>18) return 255;
  double depth=22;
  for (int step=0; step<96 && depth>-22; ++step) {
    const double x=sx*c-depth*s, z=sx*s+depth*c;
    double d=solid(x,y,z);
    if (d>.008) { depth-=d; continue; }
    constexpr double e=.025;
    double nx=solid(x+e,y,z)-solid(x-e,y,z), ny=solid(x,y+e,z)-solid(x,y-e,z),
           nz=solid(x,y,z+e)-solid(x,y,z-e);
    double mag=sqrt(nx*nx+ny*ny+nz*nz);
    if (mag<1e-8) return 185;
    double normal=(nz*c-nx*s)/mag, side=(nx*c+nz*s)/mag;
    double reflection=2*normal*ny/mag+.022*y+.007*x+side*.38;
    auto strip=[&](double at,double w) { double a=(reflection-at)/w; return exp(-a*a); };
    double light=198+25*cos(3.9*reflection-.68)+40*strip(-.14,.07)
                 -87*strip(.42,.095)+93*strip(.62,.09)-92*strip(-.70,.24)
                 +65*strip(-.87,.06)-20*side+22*(1-normal);
    return std::clamp(light,45.,253.);
  }
  return 255;
}

int main(int argc,char **argv) {
  if (argc!=2) return 1;
  Outline r;
  r.line({0,33}); r.line({4,18}); r.curve({4.7,15.4},{7,14},{10.5,14});
  r.line({24.5,14}); r.curve({29,14},{30.4,9},{25.8,9});
  r.line({5.8,9}); r.curve({7.5,3.2},{11,1},{17.2,1});
  r.line({30.5,1}); r.curve({44.5,1},{41,18.6},{28.8,21});
  r.line({37.8,33}); r.line({29.7,33}); r.curve({26.6,33},{24.7,31.9},{23.1,29.7});
  r.line({17.8,22}); r.line({13.2,22}); r.line({11.8,27.2});
  r.curve({10.6,31.7},{6.8,33},{2.7,33});
  std::ofstream svg(argv[1]);
  svg << "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 40 34\">\n  <path fill=\"#101b36\" d=\""
      << r.path.str() << "Z\"/>\n</svg>\n";
  svg.close();
  if (!svg) return 1;
  for (int j=0;j<grid;++j)
    for (int i=0;i<grid;++i)
      field[j][i]=r.distance({(i-grid*.5)/density+20,(j-grid*.5)/density+17});
  std::vector<unsigned char> frame(width*width*3);
  for (int f=0;f<144;++f) {
    const double angle=2*3.141592653589793*f/144.-.28;
    int p=0;
    for (int y=0;y<width;++y) for (int x=0;x<width;++x) {
      double tone=0;
      for (double a : {.25,.75}) for (double b : {.25,.75})
        tone+=.25*pixel((x+a-width/2)/6.45,(y+b-width/2)/6.45,cos(angle),sin(angle));
      for (double tint : {0.,4.,9.}) frame[p++]=std::min(255.,tone+tint);
    }
    if (fwrite(frame.data(),1,frame.size(),stdout)!=frame.size()) return 1;
  }
}
