from email.mime import text

from openai import OpenAI
from dotenv import load_dotenv
import os
import sounddevice as sd
import soundfile as sf
import numpy as np
import keyboard
import pygame
import time
import msvcrt
import threading
from rapidfuzz.fuzz import ratio
import json
import queue
import re
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from vexa_pop_up import initialize_popup
from waveform_overlay import (
    create_waveform,
    display_amplitude,
    hide_waveform,
    initialize_waveform,
    shutdown_application,
)
import tool_types
import vexa_tools

FUNCTIONS = {
    "open_application": vexa_tools.open_application,
    "take_screenshot": vexa_tools.take_screenshot,
    "open_popup": vexa_tools.open_popup,
}

_popup_commands: queue.Queue[tuple[str, object | None]] = queue.Queue()
_popup_interrupt = threading.Event()


def submit_popup_command(action: str) -> None:
    """Queue a command from the floating pop-up button and wake the audio loop."""
    if action == "screenshot":
        def _capture_and_queue() -> None:
            captured = vexa_tools.take_screenshot()
            _popup_commands.put(("screenshot", captured))
            _popup_interrupt.set()

        threading.Thread(target=_capture_and_queue, daemon=True).start()
        return

    _popup_commands.put((action, None))
    _popup_interrupt.set()


def _pop_latest_popup_command() -> tuple[str, object | None] | None:
    """Drain queued pop-up commands and return the most recent one."""
    latest = None
    while True:
        try:
            latest = _popup_commands.get_nowait()
        except queue.Empty:
            break
    if latest is not None:
        _popup_interrupt.clear()
    return latest

_SCREENSHOT_VERBS = {
    "take",
    "grab",
    "capture",
    "get",
    "snap",
    "make",
    "look",
    "see",
    "check",
    "view",
}
_FOLLOWUP_QUESTION_WORDS = {
    "what",
    "whats",
    "what's",
    "why",
    "how",
    "where",
    "who",
    "when",
    "which",
    "and",
    "explain",
    "tell",
    "read",
    "describe",
    "analyze",
    "fix",
    "help",
    "summarize",
    "translate",
    "find",
    "solve",
    "wrong",
    "error",
    "issue",
    "problem",
    "mean",
    "means",
}



END_LISTENING_KEYWORD = "stop listening"
START_CONVERSATION_KEYWORD = "start conversation"
END_CONVERSATION_KEYWORD = "stop conversation"
END_LOOP_KEYWORD = "power down"
MAX_MESSAGES = 10
SAMPLE_RATE = 16000
AUDIO_FILE = "user_input.wav"
TTS_FILE = "vexa_reply.mp3"
SOUNDS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Sounds")
LISTENING_SOUND = os.path.join(SOUNDS_DIR, "listening.mp3")
LISTENING_OFF_SOUND = os.path.join(SOUNDS_DIR, "listeningoff.mp3")
BEGIN_CONVERSATION_SOUND = os.path.join(SOUNDS_DIR, "begin_conversation.mp3")
END_CONVERSATION_SOUND = os.path.join(SOUNDS_DIR, "end_conversation.mp3")



#load .env vars
load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
pygame.mixer.init()

LISTENING_SFX = pygame.mixer.Sound(LISTENING_SOUND)
LISTENING_OFF_SFX = pygame.mixer.Sound(LISTENING_OFF_SOUND)
BEGIN_CONVERSATION_SFX = pygame.mixer.Sound(BEGIN_CONVERSATION_SOUND)
END_CONVERSATION_SFX = pygame.mixer.Sound(END_CONVERSATION_SOUND)

#
class MicrophoneStream:
    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        block_duration: float = 0.1,
    ):
        self.sample_rate = sample_rate
        self.block_size = int(sample_rate * block_duration)

        self.stream = sd.InputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="int16",
            blocksize=self.block_size,
        )

    def start(self):
        self.stream.start()

    def read(self, frames=None):
        frames = frames or self.block_size
        audio, overflowed = self.stream.read(frames)

        if overflowed:
            print("Warning: microphone input overflow")

        return audio.copy()

    def close(self):
        if self.stream.active:
            self.stream.stop()
        self.stream.close()

    def restart(self):
        if not self.stream.active:
            self.stream.start()
            return

        available = self.stream.read_available
        if available > 0:
            self.stream.read(available)  # Discard queued microphone data


def is_standalone_screenshot_request(transcript: str) -> bool:
    """Return True when the user asked for a screenshot without asking a question yet."""
    normalized = transcript.lower()
    words = set(re.sub(r"[^\w\s']", " ", normalized).split())

    wants_screenshot = (
        "screenshot" in normalized
        or "screen shot" in normalized
        or ("screen" in words and bool(words & _SCREENSHOT_VERBS))
    )
    if not wants_screenshot:
        return False

    return not bool(words & _FOLLOWUP_QUESTION_WORDS)


def clear_buffer():
    while msvcrt.kbhit():
        msvcrt.getch()

def wake_word_match(transcript):
    current = transcript.lower().strip()

    previous = getattr(
        wake_word_match,
        "previous_sample",
        ""
    )

    combined = f"{previous} {current}".strip()

    current_score = ratio(current, "hey vexa")
    combined_score = ratio(combined, "hey vexa")

    matched = max(current_score, combined_score) >= 75

    if matched:
        wake_word_match.previous_sample = ""
    else:
        wake_word_match.previous_sample = current

    return matched

def record_fixed_window(
    microphone,
    seconds=1.5,
    filename="wake_word.wav",
    stop_event: threading.Event | None = None,
):
    total_frames = int(seconds * SAMPLE_RATE)
    chunk_frames = microphone.block_size
    chunks = []
    remaining = total_frames

    while remaining > 0:
        if stop_event is not None and stop_event.is_set():
            return False
        read_frames = min(chunk_frames, remaining)
        chunks.append(microphone.read(read_frames))
        remaining -= read_frames

    audio = np.concatenate(chunks, axis=0)
    sf.write(filename, audio, SAMPLE_RATE)

    # if the RMS amplitude is below a threshold, consider it silence and return False
    rms = np.sqrt(
        np.mean((audio.astype(np.float32) / 32768.0) ** 2)
    )
    return bool(rms >= 0.005)


def record_audio(
    app: bool = False,
    seconds: int = 5,
    filename: str = AUDIO_FILE,
    max_seconds: int = 30,
    silence_threshold: float = 0.005,
    silence_duration: float = 2.0,
    microphone: MicrophoneStream | None = None,
    stop_event: threading.Event | None = None,
):
    
    # Short chunks make the waveform react promptly while the user speaks.
    chunk_size = int(0.05 * SAMPLE_RATE)
    chunks = []
    elapsed = 0.0
    silent_chunks = 0
    has_heard_speech = False
    while elapsed < max_seconds:
        if stop_event is not None and stop_event.is_set():
            break
        try:
            chunk = microphone.read(chunk_size)
        except Exception as e:
            print(f"Error reading microphone: {e}")
            break

        chunks.append(chunk)

        chunk_duration = len(chunk) / SAMPLE_RATE
        elapsed += chunk_duration

        samples = chunk.astype(np.float32) / 32768.0
        amplitude = float(np.sqrt(np.mean(samples * samples)))

        # Convert microphone RMS to the overlay's expected 0-1 range.
        # Roughly -50 dB is quiet and -15 dB is loud speech.
        decibels = 20.0 * np.log10(max(amplitude, 1e-7))
        visual_amplitude = float(
            np.clip((decibels + 50.0) / 35.0, 0.0, 1.0)
        )
        if app:
            display_amplitude(visual_amplitude)

        if amplitude >= silence_threshold:
            silent_chunks = 0
            has_heard_speech = True
        elif has_heard_speech:
            silent_chunks += 1

        required_silent_chunks = int(
            silence_duration / chunk_duration
        )
        if silent_chunks >= required_silent_chunks:
            break

    if chunks:
        recording = np.concatenate(chunks, axis=0)
        sf.write(filename, recording, SAMPLE_RATE)
    
    
def transcribe_audio(filename: str = AUDIO_FILE) -> str:
    with open(filename, "rb") as audio_file:
        transcript = client.audio.transcriptions.create(
            model="gpt-transcribe",
            file=audio_file,
            prompt=(
                "The speaker is giving a command to a desktop AI assistant named Vexa."
                "Listen for the wake phrase 'Vexa'. "
                "Vexa is pronounced 'VEX-uh'. "
                "The recording may contain only this short phrase."  
            ),
            
            temperature=0,
            extra_body={
                "keywords": [
                    "power down",
                    "vexa",
                ],
                "languages": ["en"],
            },
        )

    return transcript.text.strip()

def speak_text(text: str, filename: str = TTS_FILE):
    with client.audio.speech.with_streaming_response.create(
        model="gpt-4o-mini-tts",
        voice="onyx",
        #voice="nova",
        input=text
    ) as response:
        response.stream_to_file(filename)

    audio, rate = sf.read(filename, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)

    chunk = rate // 20  # One volume value every 50 ms
    volumes = [
        min(1.0, float(np.sqrt(np.mean(audio[i:i + chunk] ** 2))) * 5)
        for i in range(0, len(audio), chunk)
    ]

    pygame.mixer.music.load(filename)
    pygame.mixer.music.play()

    while pygame.mixer.music.get_busy():
        position = max(0, pygame.mixer.music.get_pos() // 50)
        display_amplitude(volumes[min(position, len(volumes) - 1)])
        time.sleep(0.1)

    display_amplitude(0.0)
    pygame.mixer.music.unload() 


def main():
    listening = False
    microphone = MicrophoneStream()
    microphone.start()
    conversation = [{
        "role": "system",
        "content": "You are Vexa, a helpful desktop AI assistant. "
        "Be clear, concise, and practical. Respond in 3 sentences or less, "
        "unless told otherwise"
        "User is talking to you through a microphone and the users words are being transcribed to you."
        "If user says 'stop listening' respond with 'No longer listening'"
        "If user says 'end conversation' respond with 'Conversation ended'"
    }]
    

    try:
        print("------Vexa Online------\n")
        
        while True:
            start = time.time()

            # Check for commands from the floating pop-up button
            popup_cmd = _pop_latest_popup_command()
            popup_action = None
            popup_payload = None
            if popup_cmd is not None:
                popup_action, popup_payload = popup_cmd
                if popup_action == "power_down":
                    print("\nVexa: Powering down.\n")
                    LISTENING_OFF_SFX.play()
                    return
                if popup_action == "stop_listening":
                    listening = False
                    hide_waveform()
                    LISTENING_OFF_SFX.play()
                    print("\nVexa: Stopped listening.\n")
                    continue
                if popup_action == "start_listening":
                    listening = True
                    LISTENING_SFX.play()
                    print("\nVexa: Listening\n")
                    continue

            # Swap to text input mode if "t+=" is pressed
            if keyboard.is_pressed("t+="):
                clear_buffer()
                user_input = input("Greyden: ").strip()
                has_user_input = True

                if END_LOOP_KEYWORD in user_input.lower():
                    break

                if user_input.lower() == "clear memory":
                    conversation = [conversation[0]]
                    print("\nVexa: Memory cleared.\n")
                    continue

            # Swap to audio input mode if "shift+q" is pressed
            if popup_action in ("wake", "start_conversation", "screenshot") or keyboard.is_pressed("shift+q"):
                if popup_action is None:
                    listening = True
                    LISTENING_SFX.play()
                    print("\nVexa: Listening\n")

                    time.sleep(0.5)  # Debounce to prevent rapid toggling
                else:
                    listening = True

            # Listen for wake word if listening is active (or enter immediately on pop-up trigger)
            if listening:
                try:
                    trigger_mode = popup_action
                    if trigger_mode is None:
                        audio_detected = record_fixed_window(
                            microphone,
                            seconds=1.5,
                            filename="wake_word.wav",
                            stop_event=_popup_interrupt,
                        )
                        if _popup_interrupt.is_set():
                            continue
                        if not audio_detected:
                            print("No audio detected")
                            continue
                        else:
                            print("Audio detected")
                        transcript = transcribe_audio(
                            "wake_word.wav"
                        ).lower()

                        print(
                            f"Wake word check transcript: {transcript}"
                        )
                        if wake_word_match(transcript):
                            trigger_mode = "wake"

                    if trigger_mode is not None:
                        convo_ended = False
                        initial_prompt = True
                        pending_screenshot = None

                        if trigger_mode == "start_conversation":
                            initial_prompt = False
                            print("\nVexa: Conversation started.\n")
                            BEGIN_CONVERSATION_SFX.play()
                            create_waveform()
                        elif trigger_mode == "screenshot":
                            if isinstance(popup_payload, str) and popup_payload.startswith("data:image/"):
                                pending_screenshot = popup_payload
                                print("\nVexa: Screenshot captured. Listening for your question...\n")
                                LISTENING_SFX.play()
                                create_waveform()
                            else:
                                print(f"\nVexa: {popup_payload}\n")
                                continue
                        else:
                            LISTENING_SFX.play()
                            create_waveform()

                        while not convo_ended:
                            mid_cmd = _pop_latest_popup_command()
                            if mid_cmd is not None:
                                mid_action, mid_payload = mid_cmd
                                if mid_action == "power_down":
                                    print("\nVexa: Powering down.\n")
                                    listening = False
                                    convo_ended = True
                                    hide_waveform()
                                    LISTENING_OFF_SFX.play()
                                    return
                                if mid_action == "stop_listening":
                                    listening = False
                                    convo_ended = True
                                    pending_screenshot = None
                                    hide_waveform()
                                    LISTENING_OFF_SFX.play()
                                    print("\nVexa: Stopped listening.\n")
                                    break
                                if mid_action == "start_listening":
                                    listening = True
                                    convo_ended = True
                                    pending_screenshot = None
                                    hide_waveform()
                                    LISTENING_SFX.play()
                                    print("\nVexa: Listening\n")
                                    break
                                if mid_action == "start_conversation":
                                    initial_prompt = False
                                    print("\nVexa: Conversation started.\n")
                                    BEGIN_CONVERSATION_SFX.play()
                                elif mid_action == "wake":
                                    LISTENING_SFX.play()
                                elif mid_action == "screenshot" and isinstance(mid_payload, str) and mid_payload.startswith("data:image/"):
                                    pending_screenshot = mid_payload
                                    print("\nVexa: Screenshot captured. Listening for your question...\n")
                                    LISTENING_SFX.play()

                            microphone.restart()
                            record_audio(
                                app=True,
                                seconds=30,
                                microphone=microphone,
                                stop_event=_popup_interrupt,
                            )
                            if _popup_interrupt.is_set():
                                continue
                            user_input = transcribe_audio()

                            print("TRANSCRIPT:", repr(user_input))

                            if END_LOOP_KEYWORD in user_input.lower():
                                print("\nVexa: Powering down.\n")
                                listening = False
                                convo_ended = True
                                LISTENING_OFF_SFX.play()
                                return

                            if START_CONVERSATION_KEYWORD in user_input.lower():
                                convo_ended = False
                                initial_prompt = False
                                print("\nVexa: Conversation started.\n")
                                BEGIN_CONVERSATION_SFX.play()
                                time.sleep(0.05)
                                continue
                            elif END_CONVERSATION_KEYWORD in user_input.lower():
                                convo_ended = True
                                initial_prompt = False
                                pending_screenshot = None
                                print("\nVexa: Conversation ended.\n")
                                END_CONVERSATION_SFX.play()
                                continue
                            elif is_standalone_screenshot_request(user_input):
                                captured = vexa_tools.take_screenshot()
                                if isinstance(captured, str) and captured.startswith("data:image/"):
                                    pending_screenshot = captured
                                    print("\nVexa: Screenshot captured. Listening for your question...\n")
                                    LISTENING_SFX.play()
                                else:
                                    pending_screenshot = None
                                    print(f"\nVexa: {captured}\n")
                                continue
                            elif initial_prompt:
                                convo_ended = True
                                initial_prompt = False

                            if END_LISTENING_KEYWORD in user_input.lower():
                                listening = False
                                convo_ended = True
                                pending_screenshot = None
                                print("\nVexa: Stopped listening.\n")
                                

                            if "clear memory" in user_input.lower():
                                conversation = [conversation[0]]
                                pending_screenshot = None
                                print("\nVexa: Memory cleared.\n")
                                continue

                            print(f"You said: {user_input}\n")

                            if not user_input.strip().strip(". "):
                                continue

                            conversation.append({
                                "role": "user",
                                "content": user_input
                            })

                            request_input = list(conversation)
                            if pending_screenshot:
                                request_input[-1] = {
                                    "role": "user",
                                    "content": [
                                        {
                                            "type": "input_text",
                                            "text": f"{user_input}\n[Screenshot captured and attached.]",
                                        },
                                        {
                                            "type": "input_image",
                                            "image_url": pending_screenshot,
                                        },
                                    ],
                                }
                                pending_screenshot = None

                            response = client.responses.create(
                                model="gpt-5.4",
                                input=request_input,
                                tools=tool_types.tools,
                            )

                            tool_calls = [
                                item for item in response.output
                                if item.type == "function_call"
                            ]
                            if tool_calls:
                                follow_up_input = list(request_input)
                                screenshot_data_url = None

                                for item in tool_calls:
                                    function_name = item.name
                                    arguments = json.loads(item.arguments)

                                    print(f"Calling: {function_name}")
                                    print(f"Arguments: {arguments}")

                                    function = FUNCTIONS.get(function_name)
                                    result = (
                                        function(**arguments)
                                        if function
                                        else f"Unknown function: {function_name}"
                                    )

                                    follow_up_input.append({
                                        "type": "function_call",
                                        "call_id": item.call_id,
                                        "name": item.name,
                                        "arguments": item.arguments,
                                    })

                                    if (
                                        function_name == "take_screenshot"
                                        and isinstance(result, str)
                                        and result.startswith("data:image/")
                                    ):
                                        screenshot_data_url = result
                                        tool_output = "Screenshot captured and attached below."
                                    else:
                                        tool_output = str(result)

                                    follow_up_input.append({
                                        "type": "function_call_output",
                                        "call_id": item.call_id,
                                        "output": tool_output,
                                    })

                                if screenshot_data_url:
                                    follow_up_input.append({
                                        "role": "user",
                                        "content": [
                                            {
                                                "type": "input_text",
                                                "text": "Here is the captured screenshot. Answer the user's question concisely.",
                                            },
                                            {
                                                "type": "input_image",
                                                "image_url": screenshot_data_url,
                                            },
                                        ],
                                    })

                                response = client.responses.create(
                                    model="gpt-5.4",
                                    input=follow_up_input,
                                    tools=tool_types.tools,
                                )

                            reply = response.output_text
                            
                            conversation.append({
                                "role": "assistant",
                                "content": reply
                            })
                            conversation = [conversation[0]] + conversation[-MAX_MESSAGES:]

                            

                            try:
                                if reply:
                                    print("\nVexa: ",reply,"\n")
                                    speak_text(reply)
                            except Exception as e:
                                print(f"Vexa: TTS error: {e}")
                            finally:
                                hide_waveform() 
                            elapsed = time.time() - start
                            time.sleep(max(0, (1/10) - elapsed))
                            

                            while pygame.mixer.music.get_busy():
                                time.sleep(0.1)

                            if not convo_ended and not _popup_interrupt.is_set():
                                create_waveform()
                                LISTENING_SFX.play()
                            
                except Exception as error:
                    print(f"Wake word check failed: {error}")

            if not listening:
                time.sleep(0.05)
                
                

    finally:
        microphone.close()


if __name__ == "__main__":
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    initialize_waveform()
    initialize_popup(submit_popup_command)

    def run_assistant() -> None:
        try:
            main()
        finally:
            shutdown_application()

    worker = threading.Thread(target=run_assistant, daemon=True)
    worker.start()

    app.exec()
