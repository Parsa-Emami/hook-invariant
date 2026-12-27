def valid_name(value):
    return isinstance(value, str) and bool(value.strip())


def transition_map(value):
    if not isinstance(value, dict):
        raise ValueError("transitions must be an object")
    result = {}
    for state, targets in value.items():
        if not valid_name(state) or not isinstance(targets, list) or not all(map(valid_name, targets)):
            raise ValueError("each transition requires a state and an array of target states")
        result[state] = set(targets)
    return result


def evaluate(data, fixture_path):
    state = data["initial"]
    transitions = transition_map(data["transitions"])
    if not valid_name(state) or not isinstance(data["deliveries"], list):
        raise ValueError("an initial state and a delivery array are required")
    applied = set()
    findings = []
    for index, delivery in enumerate(data["deliveries"]):
        if not isinstance(delivery, dict) or not valid_name(delivery.get("state")):
            raise ValueError("each delivery requires a resulting state")
        accepted = delivery["accepted"]
        resulting_state = delivery["state"]
        event_id = delivery["event_id"]
        if type(accepted) is not bool or not valid_name(event_id):
            raise ValueError("deliveries require an event ID and a boolean accepted field")
        if accepted:
            if event_id in applied:
                findings.append({"code": "duplicate_applied", "delivery": index})
            elif resulting_state not in transitions.get(state, ()):
                findings.append({"code": "invalid_transition", "delivery": index})
            applied.add(event_id)
        elif resulting_state != state:
            findings.append({"code": "rejected_event_changed_state", "delivery": index})
        state = resulting_state
    return findings
