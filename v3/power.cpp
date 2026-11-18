#include <gz/transport/Node.hh>
#include <gz/msgs/actuators.pb.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <thread>

// Quasi-static ESC speed demand, ideal disk induced power and a resistive pack.
// Constants are simulation assumptions, see V3_README.md. Never writes to PX4.
int main(int argc,char** argv) {
  if(argc!=5) return 2;
  const std::string model=argv[1], dir=argv[2];
  const double capacity=std::stod(argv[3]);
  double soc=std::stod(argv[4]);
  if(capacity<=0 || soc<=0 || soc>1) return 2;
  gz::transport::Node node;
  auto publisher=node.Advertise<gz::msgs::Actuators>("/"+model+"_0/command/v3_motor_speed");
  std::ofstream log(dir+"/power.csv");
  log<<"steady_s,soc,volts,amps,requested_max,applied_max,thrust_N\n";
  using Clock=std::chrono::steady_clock;
  auto last=Clock::now(),logged=last;
  bool alerted=false;
  std::function<void(const gz::msgs::Actuators&)> callback=[&](const gz::msgs::Actuators& input) {
    if(input.velocity_size()!=4) return;
    auto now=Clock::now();
    double dt=std::chrono::duration<double>(now-last).count(); last=now;
    const double voc=4*(3.3+0.9*soc), R=.06, k=8.54858e-6;
    auto load=[&](double v) {
      double watts=3.0;
      for(auto w:input.velocity()) {
        double t=k*std::pow(std::clamp(w,0.,1000.)*std::min(1.,v/14.8),2);
        watts+=std::pow(t,1.5)/(std::sqrt(2*1.225*3.14159*.127*.127)*.65);
      }
      return watts;
    };
    double lo=0,hi=voc;
    // Solve V + R I(V) = Voc, with an assumed 3 W hotel load / minimum 8 V rail.
    for(int i=0;i<24;i++) {
      double v=(lo+hi)/2;
      if(v+R*load(v)/std::max(8.,v)>voc) hi=v; else lo=v;
    }
    double volts=hi, amps=load(volts)/std::max(8.,volts);
    soc=std::max(0.,soc-dt*amps/(3600*capacity));
    gz::msgs::Actuators out=input;
    double thrust=0,req=0,applied=0;
    for(int i=0;i<4;i++) {
      double w=std::clamp(input.velocity(i),0.,1000.)*std::min(1.,volts/14.8);
      out.set_velocity(i,w); thrust+=k*w*w;
      req=std::max(req,input.velocity(i)); applied=std::max(applied,w);
    }
    publisher.Publish(out);
    if(!alerted && soc<=.15 && req>300) {std::ofstream(dir+"/pack-low")<<soc; alerted=true;}
    if(now-logged>=std::chrono::milliseconds(100)) {
      log<<std::chrono::duration<double>(now.time_since_epoch()).count()<<','<<soc<<','<<volts<<','<<amps<<','<<req<<','<<applied<<','<<thrust<<std::endl;
      logged=now;
    }
  };
  if(!node.Subscribe("/"+model+"_0/command/motor_speed",callback)) return 3;
  for(;;) std::this_thread::sleep_for(std::chrono::seconds(1));
}
