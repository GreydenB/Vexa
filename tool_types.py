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
    }
]