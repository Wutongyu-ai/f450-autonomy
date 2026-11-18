#include <opencv2/opencv.hpp>
#include <algorithm>
// C ABI permits the ROS Image subscriber to use the distro's installed OpenCV.
extern "C" int detect_board(const unsigned char* pixels,int width,int height,double* result) {
  try {
    cv::Mat gray(height,width,CV_8UC1,const_cast<unsigned char*>(pixels));
    std::vector<cv::Point2f> corners;
    if(!cv::findChessboardCorners(gray,{9,6},corners)) return 0;
    cv::cornerSubPix(gray,corners,{5,5},{-1,-1},{cv::TermCriteria::EPS|cv::TermCriteria::COUNT,30,.01});
    std::vector<cv::Point3f> object;
    for(int y=0;y<6;y++) for(int x=0;x<9;x++) object.emplace_back((x-4)*.03,(y-2.5)*.03,0);
    cv::Mat K=(cv::Mat_<double>(3,3)<<600,0,width/2.,0,600,height/2.,0,0,1),rot,pos;
    if(!cv::solvePnP(object,corners,K,cv::noArray(),rot,pos)) return 0;
    std::vector<cv::Point2f> reproj; cv::projectPoints(object,rot,pos,K,cv::noArray(),reproj);
    for(int i=0;i<3;i++) result[i]=pos.at<double>(i);
    result[3]=cv::norm(corners,reproj,cv::NORM_L2)/std::sqrt(corners.size());
    return pos.at<double>(2)>0 && result[3]<3;
  } catch(const cv::Exception&) {return 0;}
}
extern "C" int load_image(const char* path,unsigned char* out,int w,int h) {
 auto im=cv::imread(path,cv::IMREAD_GRAYSCALE);
 if(im.empty() || im.cols!=w || im.rows!=h) return 0;
 std::copy(im.datastart,im.dataend,out); return 1;
}
