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
        "type": "function", "name": "read_text",
        "description": "Read actual text in a Document or Edit control from observe_window using Windows TextPattern. A list of controls contains names, not their document contents. If unavailable, use inspect_screen for visible text.",
        "parameters": {"type": "object", "properties": {"control_id": {"type": "string"}}, "required": ["control_id"], "additionalProperties": False}
    },
    {
        "type": "function", "name": "italicize_text",
        "description": "Italicize an exact phrase that appears once, or the entire Document if target_text is empty. Uses Markdown markers in .md files or Ctrl+I in Word/Google Docs after selecting text. In plain-text editors explains why true italics are unavailable and makes no changes. First read_text to confirm the poem and obtain its control ID.",
        "parameters": {"type": "object", "properties": {"control_id": {"type": "string"}, "target_text": {"type": "string"}}, "required": ["control_id", "target_text"], "additionalProperties": False}
    },
    {
        "type": "function", "name": "type_text",
        "description": "For an Edit control from observe_window, replace its contents. For a Document such as a code editor, focus it and type literal text at the cursor. Never submit a form.",
        "parameters": {"type": "object", "properties": {"control_id": {"type": "string"}, "text": {"type": "string"}}, "required": ["control_id", "text"], "additionalProperties": False}
    },
    {
        "type": "function", "name": "inspect_screen",
        "description": "Capture a screenshot for vision only if the active window's accessibility controls cannot express the task. Follow with click_point if a visual click is necessary.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
    },
    {
        "type": "function", "name": "click_point",
        "description": "Ask the user to approve a visual click at x,y PIXELS RELATIVE TO THE IMAGE from the latest inspect_screen screenshot. The image top-left is (0,0). Never pass absolute desktop coordinates. Requires a fresh screenshot and the same active window.",
        "parameters": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"], "additionalProperties": False}
    }
]
