// Explicit simulation-only ROS command endpoint -> isolated Ignition partition.
#include <ignition/msgs/boolean.pb.h>
#include <ignition/msgs/double_v.pb.h>

#include <ignition/transport/Node.hh>
#include <rclcpp/rclcpp.hpp>
#include <std_msgs/msg/bool.hpp>
#include <std_msgs/msg/float64_multi_array.hpp>

class Commands : public rclcpp::Node {
 public:
  Commands() : Node("piper_sim_commands") {
    targets = transport.Advertise<ignition::msgs::Double_V>("/piper_sim/joint_targets");
    clear = transport.Advertise<ignition::msgs::Boolean>("/piper_sim/clear");
    joints = create_subscription<std_msgs::msg::Float64MultiArray>(
        "/piper_sim/joint_targets", 10,
        [this](std_msgs::msg::Float64MultiArray::ConstSharedPtr msg) {
          if (msg->data.size() != 6) return;
          ignition::msgs::Double_V command;
          for (double value : msg->data) command.add_data(value);
          targets.Publish(command);
        });
    reset = create_subscription<std_msgs::msg::Bool>(
        "/piper_sim/clear", 10, [this](std_msgs::msg::Bool::ConstSharedPtr msg) {
          ignition::msgs::Boolean command;
          command.set_data(msg->data);
          clear.Publish(command);
        });
  }

 private:
  ignition::transport::Node transport;
  ignition::transport::Node::Publisher targets, clear;
  rclcpp::Subscription<std_msgs::msg::Float64MultiArray>::SharedPtr joints;
  rclcpp::Subscription<std_msgs::msg::Bool>::SharedPtr reset;
};

int main(int argc, char **argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<Commands>());
  rclcpp::shutdown();
}
