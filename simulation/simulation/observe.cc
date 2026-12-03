#include <ignition/msgs/double_v.pb.h>
#include <ignition/msgs/image.pb.h>

#include <chrono>
#include <fstream>
#include <ignition/transport/Node.hh>
#include <mutex>
#include <string>
#include <thread>

// Capture actual renderer output and independent tool truth for bounded acceptance.
int main(int argc, char **argv) {
  if (argc < 2 || argc > 3) return 2;
  const std::string directory(argv[1]);
  std::ofstream states(directory + "/tool.csv");
  states << "wall_s,x,y,z,ink_dots,contact,reset_count\n";
  std::mutex mutex;
  ignition::transport::Node node;
  const auto start = std::chrono::steady_clock::now();
  int frames = 0;
  auto state = [&](const ignition::msgs::Double_V &message) {
    if (message.data_size() != 6) return;
    std::lock_guard<std::mutex> lock(mutex);
    states << std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    for (double value : message.data()) states << ',' << value;
    states << std::endl;
  };
  auto image = [&](const ignition::msgs::Image &message) {
    std::lock_guard<std::mutex> lock(mutex);
    // RGB_INT8 in this fixed camera. Do not interpret arbitrary image encodings.
    if (message.data().size() != message.width() * message.height() * 3) return;
    if (++frames % 10 != 1) return;
    std::ofstream output(directory + "/camera.ppm", std::ios::binary);
    output << "P6\n" << message.width() << " " << message.height() << "\n255\n";
    output.write(message.data().data(), message.data().size());
    std::ofstream counter(directory + "/camera-frames.txt");
    counter << frames;
  };
  node.Subscribe<ignition::msgs::Double_V>("/piper_sim/tool_state", state);
  node.Subscribe<ignition::msgs::Image>("/piper_sim/camera/image", image);
  auto overview = [&](const ignition::msgs::Image &message) {
    if (message.data().size() != message.width() * message.height() * 3) return;
    static unsigned received = 0;
    if (++received % 10 != 1) return;
    std::ofstream output(directory + "/overview.ppm", std::ios::binary);
    output << "P6\n" << message.width() << " " << message.height() << "\n255\n";
    output.write(message.data().data(), message.data().size());
  };
  node.Subscribe<ignition::msgs::Image>("/piper_sim/debug/overview", overview);
  const int duration = argc == 3 ? std::stoi(argv[2]) : 90;
  if (duration < 0 || duration > 1800) return 3;
  if (duration == 0) {
    while (true) std::this_thread::sleep_for(std::chrono::seconds(1));
  } else {
    std::this_thread::sleep_for(std::chrono::seconds(duration));
  }
}
