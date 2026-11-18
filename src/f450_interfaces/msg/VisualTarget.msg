uint8 SEARCHING=0
uint8 TRACKING=1
uint8 LOST=2
std_msgs/Header header
geometry_msgs/Point position
float32 confidence
uint32 track_id
uint8 tracking_state
