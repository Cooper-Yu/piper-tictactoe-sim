// Original contact-height ink prototype. No course plugins or assets are used.
#include <ignition/msgs/boolean.pb.h>
#include <ignition/msgs/double_v.pb.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <ignition/gazebo/Model.hh>
#include <ignition/gazebo/SdfEntityCreator.hh>
#include <ignition/gazebo/System.hh>
#include <ignition/gazebo/Util.hh>
#include <ignition/gazebo/components/Geometry.hh>
#include <ignition/gazebo/components/JointPosition.hh>
#include <ignition/gazebo/components/JointPositionReset.hh>
#include <ignition/gazebo/components/JointVelocityCmd.hh>
#include <ignition/gazebo/components/Link.hh>
#include <ignition/gazebo/components/Material.hh>
#include <ignition/gazebo/components/Model.hh>
#include <ignition/gazebo/components/Name.hh>
#include <ignition/gazebo/components/ParentEntity.hh>
#include <ignition/gazebo/components/Pose.hh>
#include <ignition/gazebo/components/Static.hh>
#include <ignition/gazebo/components/Visual.hh>
#include <ignition/gazebo/components/World.hh>
#include <ignition/plugin/Register.hh>
#include <ignition/transport/Node.hh>
#include <mutex>
#include <sdf/Geometry.hh>
#include <sdf/Link.hh>
#include <sdf/Material.hh>
#include <sdf/Model.hh>
#include <sdf/Sphere.hh>
#include <sdf/Visual.hh>
#include <sstream>
#include <string>

namespace piper_sim {
namespace gz = ignition::gazebo;
namespace c = ignition::gazebo::components;

/// Simulation-only velocity servos and geometric nib contact / RGB-visible ink.
/// No force, pressure, friction, or speed-dependent ink accuracy is claimed.
class Drawing : public gz::System, public gz::ISystemConfigure, public gz::ISystemPreUpdate {
 public:
  void Configure(const gz::Entity &_entity, const std::shared_ptr<const sdf::Element> &_sdf,
                 gz::EntityComponentManager &_ecm, gz::EventManager &_events) override {
    gz::Model model(_entity);
    ecm = &_ecm;
    tipLink = model.LinkByName(_ecm, "link6");
    world = _ecm.EntityByComponents(c::World());
    if (!world) throw std::runtime_error("World entity missing during model initialization");
    boardX = _sdf->Get<double>("board_x");
    boardY = _sdf->Get<double>("board_y");
    boardZ = _sdf->Get<double>("board_z");
    width = _sdf->Get<double>("board_width");
    height = _sdf->Get<double>("board_height");
    offset = _sdf->Get<double>("tip_offset");
    std::istringstream resetValues(_sdf->Get<std::string>("reset_xyz"));
    resetValues >> resetX >> resetY >> resetZ;
    resetRadius = _sdf->Get<double>("reset_radius");
    std::istringstream values(_sdf->Get<std::string>("initial_joints"));
    for (size_t i = 0; i < 6; ++i) {
      values >> target[i];
      joints[i] = model.JointByName(_ecm, "joint" + std::to_string(i + 1));
      if (!joints[i] || !tipLink) throw std::runtime_error("Required Piper joint or link6 missing");
      _ecm.CreateComponent(joints[i], c::JointPosition());
      _ecm.CreateComponent(joints[i], c::JointPositionReset({target[i]}));
      _ecm.CreateComponent(joints[i], c::JointVelocityCmd({0.}));
    }
    creator = std::make_unique<gz::SdfEntityCreator>(_ecm, _events);
    transport.Subscribe("/piper_sim/joint_targets", &Drawing::Targets, this);
    transport.Subscribe("/piper_sim/clear", &Drawing::ClearRequest, this);
    state = transport.Advertise<ignition::msgs::Double_V>("/piper_sim/tool_state");
  }

  void PreUpdate(const gz::UpdateInfo &_info, gz::EntityComponentManager &_ecm) override {
    if (_info.paused) return;
    std::array<double, 6> desired;
    {
      std::lock_guard<std::mutex> lock(mutex);
      desired = target;
    }
    for (size_t i = 0; i < 6; ++i) {
      auto positions = _ecm.Component<c::JointPosition>(joints[i]);
      if (positions && !positions->Data().empty()) {
        const double speed = std::clamp(10. * (desired[i] - positions->Data()[0]), -.6, .6);
        _ecm.SetComponentData<c::JointVelocityCmd>(joints[i], {speed});
      }
    }
    const auto pose = gz::worldPose(tipLink, _ecm);
    const auto tip = pose.Pos() + pose.Rot().RotateVector({0, 0, offset});
    const bool onButton = std::hypot(tip.X() - resetX, tip.Y() - resetY) < resetRadius &&
                          std::abs(tip.Z() - resetZ) <= .001;
    bool clear = false;
    {
      std::lock_guard<std::mutex> lock(mutex);
      clear = clearRequested;
      clearRequested = false;
    }
    if (clear || (onButton && !buttonPressed)) {
      if (inkRoot) _ecm.RequestRemoveEntity(inkRoot, true);
      inkRoot = inkLink = gz::kNullEntity;
      count = 0;
      ++resets;
      previousContact = false;
    }
    buttonPressed = onButton;
    const bool contact = std::abs(tip.Z() - boardZ) <= .0008 &&
                         std::abs(tip.X() - boardX) <= width / 2 &&
                         std::abs(tip.Y() - boardY) <= height / 2;
    // Only the simulation renderer knows this truth. No contact/pressure ROS sensor.
    if (contact && count < 6000 && (!previousContact || tip.Distance(lastInk) >= .0007)) {
      AddDot(tip.X(), tip.Y());
      lastInk = tip;
    }
    previousContact = contact;
    const double now = std::chrono::duration<double>(_info.simTime).count();
    if (now - lastReport >= .05) {
      ignition::msgs::Double_V message;
      for (double value : {tip.X(), tip.Y(), tip.Z(), static_cast<double>(count), contact ? 1. : 0.,
                           static_cast<double>(resets)})
        message.add_data(value);
      state.Publish(message);
      lastReport = now;
    }
  }

 private:
  void Targets(const ignition::msgs::Double_V &_message) {
    if (_message.data_size() != 6) return;
    for (double value : _message.data())
      if (!std::isfinite(value)) return;
    static constexpr double lower[6] = {-2.618, 0, -2.967, -1.745, -1.22, -2.0944};
    static constexpr double upper[6] = {2.618, 3.14, 0, 1.745, 1.22, 2.0944};
    for (int i = 0; i < 6; ++i)
      if (_message.data(i) < lower[i] || _message.data(i) > upper[i]) return;
    std::lock_guard<std::mutex> lock(mutex);
    for (size_t i = 0; i < 6; ++i) target[i] = _message.data(static_cast<int>(i));
  }

  void ClearRequest(const ignition::msgs::Boolean &_request) {
    if (!_request.data()) return;
    std::lock_guard<std::mutex> lock(mutex);
    clearRequested = true;
  }

  void CreateInkRoot() {
    sdf::Model dot;
    dot.SetName("ink");
    dot.SetStatic(true);
    sdf::Link link;
    link.SetName("ink_link");
    dot.AddLink(link);
    inkRoot = creator->CreateEntities(&dot);
    creator->SetParent(inkRoot, world);
    // Resolve the canonical child from the complete SDF-created model.
    inkLink = gz::Model(inkRoot).LinkByName(*ecm, "ink_link");
  }

  void AddDot(double _x, double _y) {
    if (!inkRoot) CreateInkRoot();
    sdf::Visual visual;
    visual.SetName("dot_" + std::to_string(++count));
    visual.SetRawPose(ignition::math::Pose3d(_x, _y, boardZ + .00015, 0, 0, 0));
    sdf::Sphere sphere;
    sphere.SetRadius(.00065);
    sdf::Geometry geometry;
    geometry.SetType(sdf::GeometryType::SPHERE);
    geometry.SetSphereShape(sphere);
    visual.SetGeom(geometry);
    sdf::Material material;
    material.SetAmbient({.84, .94, .88, 1});
    material.SetDiffuse({.84, .94, .88, 1});
    visual.SetMaterial(material);
    creator->SetParent(creator->CreateEntities(&visual), inkLink);
  }

  gz::Entity world{}, tipLink{};
  gz::Entity inkRoot{}, inkLink{};
  gz::EntityComponentManager *ecm{};
  std::unique_ptr<gz::SdfEntityCreator> creator;
  std::array<gz::Entity, 6> joints{};
  std::array<double, 6> target{};
  std::mutex mutex;
  ignition::transport::Node transport;
  ignition::transport::Node::Publisher state;
  ignition::math::Vector3d lastInk;
  double boardX{}, boardY{}, boardZ{}, width{}, height{}, offset{}, lastReport{};
  double resetX{}, resetY{}, resetZ{}, resetRadius{};
  bool previousContact{false};
  bool buttonPressed{false}, clearRequested{false};
  unsigned resets{0};
  unsigned count{0};
};
}  // namespace piper_sim

IGNITION_ADD_PLUGIN(piper_sim::Drawing, ignition::gazebo::System,
                    piper_sim::Drawing::ISystemConfigure, piper_sim::Drawing::ISystemPreUpdate)
