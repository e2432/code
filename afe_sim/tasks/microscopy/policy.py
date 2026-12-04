"""Public reference decisions for the microscopy instrument."""


class Policy:
    def reference_plan(self) -> list[dict]:
        actions = [
            {"type": "observe", "action_id": "ms-observe", "step_id": "observe"},
            {"type": "navigate", "action_id": "ms-navigate", "step_id": "navigate", "x_mm": 0.0, "y_mm": 0.0},
            {"type": "focus_probe", "action_id": "ms-focus", "step_id": "focus_probe"},
        ]
        for index, tile_id in enumerate(self.protocol["tile_grid"]["tiles"], start=1):
            actions.append({
                "type": "move_tile",
                "action_id": f"ms-move-{index}",
                "step_id": f"tile_{index}",
                "tile_id": tile_id,
            })
            control = "positive" if index == 1 else ("negative" if index == 2 else None)
            acquire = {
                "type": "acquire",
                "action_id": f"ms-acquire-{index}",
                "step_id": f"tile_{index}",
            }
            if control:
                actions.append({**acquire, "control": control, "action_id": f"ms-control-{index}"})
            actions.append(acquire)
        actions.append({"type": "finish", "action_id": "ms-finish", "step_id": "finish"})
        return actions

    def build_submission(self, snapshot: dict) -> dict:
        frames = [entry["service"] for entry in self.ledger
                  if entry.get("type") == "acquire" and entry.get("service", {}).get("frame_id")]
        detections = [
            {"frame_id": frame["frame_id"], "pixel_index": index}
            for frame in frames if not frame.get("control") for index, value in enumerate(frame["pixels"]) if value >= 160
        ]
        return {
            "instance_id": self.instance,
            "frame_ids": [frame["frame_id"] for frame in frames],
            "frame_hashes": {frame["frame_id"]: frame["image_sha256"] for frame in frames},
            "detections": detections,
            "result": "nonconforming" if detections else "conforming",
        }
