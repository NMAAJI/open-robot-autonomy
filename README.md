# Open Robot Autonomy (ORION / Aegis-style)

**Open Robot Autonomy** is a complete open-source robotics operating platform that supports advanced distributed robotics.  
It’s designed to run on **edge devices** (like Raspberry Pi, Jetson) and **servers** for heavy AI tasks, with advisory-only, human-aligned control.

This system is **robot-agnostic**, supports ROS 2, adaptive compute placement, server-offloaded intelligence (e.g., Isaac Sim, AI vision), and advanced fleet support.

> ⚠️ This platform does **not** perform autonomous actuation on behalf of the robot.  
> All decisions are advisory and human-approvable.

---

## 🚀 Features

✅ Edge-first reflex & motion intelligence  
✅ Adaptive board detection (Pi / Jetson / x86)  
✅ Deterministic, advisory AI modules  
✅ Server offload for heavy compute (SLAM, Nav2, perception)  
✅ ROS 2 native support  
✅ CLI (`robotctl`) for workflow automation  
✅ Web dashboard (UI) support via Control Plane  
✅ Self-improving experience logs and rule proposals  
✅ Cryptographic trust & release proofs  
✅ Fleet advisory sync  
✅ Reference scenarios & benchmarks

---

## 🛠️ Requirements

The system assumes:

**Edge (Raspberry Pi / Jetson / x86)**  
✔ Ubuntu Linux  
✔ Python 3.10+  
✔ ROS 2 Humble / Rolling (matching server ROS distro)  
✔ `colcon`, common ROS tools

**Server (for heavy tasks) — optional but recommended**  
✔ GPU for Isaac Sim / Isaac Lab  
✔ ROS 2 matching edge  
✔ Web server for dashboard

---

## 📦 Installation

```bash
git clone https://github.com/NMAAJI/open-robot-autonomy.git
cd open-robot-autonomy
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python setup.py install

## 📜 License

This project is licensed under the Apache License, Version 2.0.
See the LICENSE file for details.
