#include <ignition/msgs/double_v.pb.h>

#include <chrono>
#include <fstream>
#include <ignition/transport/Node.hh>
#include <sstream>
#include <thread>

// Replay already bounded simulation joint samples. Never speaks ROS or hardware.
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  ignition::transport::Node node;
  auto publisher = node.Advertise<ignition::msgs::Double_V>("/piper_sim/joint_targets");
  std::ifstream input(argv[1]);
  if (!input) return 3;
  for (int attempt = 0; attempt < 100 && !publisher.HasConnections(); ++attempt)
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
  if (!publisher.HasConnections()) return 4;
  std::string line;
  while (std::getline(input, line)) {
    std::istringstream row(line);
    ignition::msgs::Double_V message;
    double value;
    for (int joint = 0; joint < 6; ++joint) {
      if (!(row >> value)) return 5;
      message.add_data(value);
    }
    publisher.Publish(message);
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
  }
  return 0;
}
