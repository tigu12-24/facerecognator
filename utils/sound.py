# utils/sound.py
# This module contains utility functions related to playing sounds.
# It is refactored to use pygame.mixer for potentially more robust sound playback.

import os
import threading # For playing sound in a separate thread
# Removed playsound import
import pygame.mixer # Import pygame.mixer instead

# --- Configuration and Paths ---
# Paths are passed externally.

# --- Initialize Pygame Mixer (Important!) ---
# Initialize the mixer module. This needs to happen before loading or playing sounds.
# We'll initialize it here when the module is imported.
# Add error handling in case initialization fails.
print("[DEBUG - SoundUtil] Attempting to initialize Pygame mixer...") # Added debug print
try:
    pygame.mixer.init()
    print("[DEBUG - SoundUtil] Pygame mixer initialized successfully.")
except Exception as e:
    print(f"[DEBUG - SoundUtil] Error initializing Pygame mixer: {e}")
    print("[DEBUG - SoundUtil] Sound playback may not work.")


# --- Utility Functions ---

def play_sound(sound_file):
    """
    Plays a sound file using pygame.mixer in a separate thread.
    sound_file: The absolute path to the sound file (.wav, .mp3, etc. supported by pygame.mixer).
    """
    # Check if the sound file exists before attempting to play
    if not os.path.exists(sound_file):
        print(f"[DEBUG - SoundUtil] Sound file not found: {sound_file}")
        return # Exit if file doesn't exist

    # Check if the mixer is initialized
    if not pygame.mixer.get_init():
        print("[DEBUG - SoundUtil] Pygame mixer is not initialized. Cannot play sound.")
        return # Exit if mixer failed to initialize

    try:
        # Use a simple print to confirm sound attempt
        print(f"[DEBUG - SoundUtil] Attempting to play sound using pygame.mixer: {sound_file}")

        # Load the sound file
        # This might raise an exception if the file format is not supported or corrupted
        sound = pygame.mixer.Sound(sound_file)

        # Play the sound in a separate thread
        # We still use a thread to avoid blocking the GUI, although pygame.mixer.Sound.play()
        # is generally non-blocking itself unless the sound is very long.
        # The thread ensures the sound object is managed correctly.
        def _play_sound_thread_target():
            try:
                sound.play()
                # pygame.mixer.Sound.play() returns a Channel object.
                # We could wait for the sound to finish playing if needed, but not necessary here.
                # print(f"[DEBUG - SoundUtil] Successfully started playing sound: {sound_file}") # Debug print on success
            except Exception as e:
                 print(f"[DEBUG - SoundUtil] Error during sound playback in thread for {sound_file}: {e}")


        threading.Thread(target=_play_sound_thread_target, daemon=True).start()


    except pygame.error as e:
        print(f"[DEBUG - SoundUtil] Pygame error loading or playing sound {sound_file}: {e}")
        # This catches errors related to pygame's sound handling
    except Exception as e:
        # This catches other potential errors during sound object creation or thread start
        print(f"[DEBUG - SoundUtil] An unexpected error occurred in play_sound for {sound_file}: {e}")

