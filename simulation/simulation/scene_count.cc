#include <ignition/msgs/empty.pb.h>
#include <ignition/msgs/scene.pb.h>

#include <ignition/transport/Node.hh>
#include <iostream>
int main() {
  ignition::transport::Node node;
  ignition::msgs::Empty request;
  ignition::msgs::Scene scene;
  bool result = false;
  if (!node.Request("/world/drawing_lab/scene/info", request, 3000, scene, result) || !result)
    return 1;
  unsigned roots = 0, visuals = 0;
  for (const auto &model : scene.model()) {
    if (model.name() == "ink") {
      ++roots;
      for (const auto &link : model.link()) visuals += link.visual_size();
    }
  }
  std::cout << "{\"ink_roots\":" << roots << ",\"ink_visuals\":" << visuals << "}\n";
}
