# utils/encryption.py
# This module contains functions for encrypting and decrypting data,
# used for backup and restore functionality.
# It is refactored to remove internal path calculations.

import os
import base64
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
from cryptography.fernet import Fernet
# Removed sys import as base_path calculation is removed


# --- Configuration and Paths ---
# Removed base_path and all related path calculations (KNOWN_FACES_DIR, etc.)
# The functions in this module will now accept file paths as arguments.


# --- Encryption Functions ---

def derive_key(password: str, salt: bytes) -> bytes:
    """
    Derives a cryptographic key from a password and salt using PBKDF2HMAC.
    password: The user's password (string).
    salt: A unique salt (bytes).
    Returns the derived key (bytes).
    """
    if not isinstance(password, bytes):
        password_bytes = password.encode('utf-8') # Ensure password is bytes
    else:
        password_bytes = password

    # Use PBKDF2HMAC with SHA256 for key derivation
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(default_backend()),
        length=32, # Length of the derived key in bytes (for Fernet, needs 32 bytes)
        salt=salt,
        iterations=100000, # Recommended number of iterations
        backend=default_backend()
    )
    # Derive the key and return it (Fernet key must be URL-safe base64)
    return base64.urlsafe_b64encode(kdf.derive(password_bytes))


# Modified to accept the output_filepath explicitly
def encrypt_file(input_filepath: str, output_filepath: str, password: str) -> bool:
    """
    Encrypts a file using Fernet symmetric encryption.
    input_filepath: The path to the file to encrypt.
    output_filepath: The path where the encrypted file will be saved (e.g., ending in .enc).
    password: The password used for key derivation.
    Returns True on success, False on failure.
    """
    # Generate a salt for key derivation (should be unique for each encryption)
    # A simple way is to use os.urandom
    salt = os.urandom(16)

    # Derive the encryption key from the password and salt
    key = derive_key(password, salt)

    # Create a Fernet cipher instance
    cipher_suite = Fernet(key)

    try:
        # Read the original file content
        with open(input_filepath, 'rb') as f:
            file_data = f.read()

        # Encrypt the data
        encrypted_data = cipher_suite.encrypt(file_data)

        # Write the salt and then the encrypted data to the output file
        # The salt is saved at the beginning of the file so it can be read during decryption
        # Ensure the output directory exists
        os.makedirs(os.path.dirname(output_filepath), exist_ok=True)
        with open(output_filepath, 'wb') as f:
            f.write(salt) # Write the salt first (16 bytes)
            f.write(encrypted_data) # Write the encrypted data

        print(f"[DEBUG - Encryption] File encrypted successfully: {output_filepath}")
        return True # Indicate success

    except FileNotFoundError:
        print(f"[DEBUG - Encryption] Error: Input file not found for encryption: {input_filepath}")
        return False # Indicate failure
    except Exception as e:
        print(f"[DEBUG - Encryption] Error during file encryption {input_filepath} to {output_filepath}: {e}")
        return False # Indicate failure


# Modified to return decrypted data (bytes) instead of writing to a fixed file
def decrypt_file(encrypted_filepath: str, password: str) -> bytes | None:
    """
    Decrypts an encrypted file using Fernet symmetric encryption.
    encrypted_filepath: The path to the encrypted file (e.g., ending in .enc).
    password: The password used for key derivation during encryption.
    Returns the decrypted data (bytes) or None if decryption fails.
    """
    try:
        # Read the salt (first 16 bytes) and the encrypted data from the file
        with open(encrypted_filepath, 'rb') as f:
            # Ensure the file is large enough to contain the salt (16 bytes)
            file_content = f.read()
            if len(file_content) < 16:
                 print(f"[DEBUG - Encryption] Error: Encrypted file is too small to contain salt: {encrypted_filepath}")
                 return None # Indicate failure

            salt = file_content[:16] # Read the salt (first 16 bytes)
            encrypted_data = file_content[16:] # Read the rest of the file (encrypted data)


        # Derive the decryption key from the password and the read salt
        key = derive_key(password, salt)

        # Create a Fernet cipher instance with the derived key
        cipher_suite = Fernet(key)

        # Decrypt the data
        decrypted_data = cipher_suite.decrypt(encrypted_data)

        print(f"[DEBUG - Encryption] File decrypted successfully: {encrypted_filepath}")
        return decrypted_data # Return the decrypted data

    except FileNotFoundError:
        print(f"[DEBUG - Encryption] Error: Encrypted file not found for decryption: {encrypted_filepath}")
        return None # Return None on file not found
    except Exception as e:
        print(f"[DEBUG - Encryption] Error during file decryption {encrypted_filepath}: {e}")
        # This could be due to incorrect password, corrupted file, etc.
        return None # Return None on decryption failure
