tools = [
    {
        "type": "function",
        "name": "open_application",
        "description": "Open Stated Application.",
        "parameters": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "Name of the application to open"
                }
            },
            "required": ["app_name"],
            "additionalProperties": False
        }
    },
    {
        "type": "function",
        "name": "take_screenshot",
        "description": "Take a screenshot of the user's screen so GPT can see it and answer their question.",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "The user's question or request about what is on the screen"
                }
            },
            "required": ["question"],
            "additionalProperties": False
        }
    },
    {
        "type": "function",
        "name": "open_popup",
        "description": "Show or reopen the floating Vexa pop-up button on the screen if it was closed.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False
        }
    },
    {
        "type": "function", "name": "observe_window",
        "description": "Read the visible controls of the active Windows app as text. Start desktop tasks here; no screenshot or image model is needed.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
    },
    {
        "type": "function", "name": "click_control",
        "description": "Activate a control ID from the latest observe_window result. Observe again after acting. Sending, deleting, and purchases require the user's manual action.",
        "parameters": {"type": "object", "properties": {"control_id": {"type": "string"}}, "required": ["control_id"], "additionalProperties": False}
    },
    {
        "type": "function", "name": "type_text",
        "description": "Replace text in an Edit control from observe_window. This never submits the form.",
        "parameters": {"type": "object", "properties": {"control_id": {"type": "string"}, "text": {"type": "string"}}, "required": ["control_id", "text"], "additionalProperties": False}
    },
    {
        "type": "function", "name": "inspect_screen",
        "description": "Capture a screenshot for vision only if the active window's accessibility controls cannot express the task. Follow with click_point if a visual click is necessary.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
    },
    {
        "type": "function", "name": "click_point",
        "description": "Ask the user to approve a visual click at desktop coordinates x,y in the latest inspect_screen screenshot. Requires a fresh screenshot and the same active window.",
        "parameters": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"], "additionalProperties": False}
    }
]
