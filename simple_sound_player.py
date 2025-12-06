# simple_sound_player.py
# A simple script to test playing a sound file using pygame.mixer.

import pygame.mixer
import time
import os

# --- Configuration ---
# IMPORTANT: Replace "YourWindowsUsername" below with YOUR ACTUAL Windows username.
# The path structure is based on where you said your files are located:
# Desktop/FaceRecognizer/assets/sounds/
# This assumes your Desktop is directly under your user directory on the C: drive.
# If your setup is different, you MUST adjust this path accordingly.
SOUND_FILE_PATH = r"C:\Users\YourWindowsUsername\Desktop\FaceRecognizer\assets\sounds\granted.wav"

# You can change 'granted.wav' to 'denied.wav' to test the other file.
# SOUND_FILE_PATH = r"C:\Users\YourWindowsUsername\Desktop\FaceRecognizer\assets\sounds\denied.wav"


# --- Initialize Pygame Mixer ---
print("Attempting to initialize Pygame mixer...")
try:
    pygame.mixer.init()
    print("Pygame mixer initialized successfully.")
except Exception as e:
    print(f"Error initializing Pygame mixer: {e}")
    print("Sound playback may not work.")
    # We won't exit immediately here, so we can still print the file not found error if that's the case.


# --- Play Sound ---
# Check if the mixer initialized successfully before trying to play
if pygame.mixer.get_init():
    if not os.path.exists(SOUND_FILE_PATH):
        print(f"Error: Sound file not found at {SOUND_FILE_PATH}")
    else:
        try:
            print(f"Attempting to load and play sound: {SOUND_FILE_PATH}")
            sound = pygame.mixer.Sound(SOUND_FILE_PATH)
            sound.play()
            print("Sound playback started.")

            # Keep the script running briefly so the sound has time to play
            # Adjust the time.sleep duration based on the length of your sound file
            time.sleep(3) # Increased sleep slightly to be sure

        except pygame.error as e:
            print(f"Pygame error loading or playing sound: {e}")
            print("This might be due to an unsupported file format or other playback issue.")
        except Exception as e:
            print(f"An unexpected error occurred during playback: {e}")
else:
    print("Pygame mixer failed to initialize. Cannot attempt sound playback.")


# --- Quit Pygame Mixer (Optional but good practice) ---
# pygame.mixer.quit() # Uncomment if you want to explicitly quit the mixer

print("Script finished.")
