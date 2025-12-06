# FaceRecognizer - Student Meal Access Control System

A face recognition-based meal access control system designed for university cafeterias. This system uses facial recognition technology to manage and monitor student meal access during designated meal times.

## Features

- **Face Recognition**: Real-time face recognition using webcam for student identification
- **Meal Time Management**: Configurable meal periods (Breakfast, Lunch, Dinner) with time-based access control
- **Daily Limits**: Configurable daily meal limits per student
- **Access Logging**: Comprehensive logging of all access attempts with detailed reports
- **Student Management**: Add, edit, delete, and manage student records with face images
- **Admin Panel**: Secure admin authentication and credential management
- **Manual Override**: Admin capability to manually grant/deny access
- **Sound Notifications**: Audio feedback for access granted/denied events

## Requirements

- Python 3.7 or higher
- Webcam/Camera
- Windows/macOS/Linux

## Installation

1. Clone the repository:
```bash
git clone https://github.com/YOUR_USERNAME/FaceRecognizer.git
cd FaceRecognizer
```

2. Install required dependencies:
```bash
pip install -r requirements.txt
```

3. Run the application:
```bash
python main.py
```

## First Time Setup

On first launch, the application will prompt you to create an admin account. After creating the admin account, you can:

1. Log in with your admin credentials
2. Add students through the "Manage Students" page
3. Capture face images for each student
4. Configure meal times and daily limits in Settings
5. Start face recognition from the Home page

## Project Structure

```
FaceRecognizer/
├── main.py                 # Application entry point
├── app_controller.py       # Main application controller
├── db/
│   └── database.py        # Database operations
├── logic/
│   ├── face_recognition.py # Face recognition logic
│   └── face_capture.py     # Face capture functionality
├── ui/
│   ├── home_page.py        # Main recognition interface
│   ├── add_student_page.py # Student management
│   ├── access_log_page.py  # Access logs viewer
│   ├── settings_page.py    # Application settings
│   ├── login.py            # Admin login
│   └── admin_setup.py      # Initial admin setup
├── utils/
│   ├── sound.py            # Sound playback utilities
│   └── encryption.py       # Encryption utilities
├── assets/
│   └── sounds/             # Sound files
├── known_faces/            # Student face images (created at runtime)
└── data/                   # Database files (created at runtime)
```

## Usage

### Adding Students

1. Navigate to "Manage Students" from the sidebar
2. Click "Add New Student"
3. Enter Student ID, Name, and Department
4. Capture face images using the webcam (recommended: 3-5 images)
5. Click "Save Student"

### Starting Recognition

1. Go to the Home page
2. Click "Start Recognition"
3. Students will be identified automatically when they appear in front of the camera
4. Access will be granted or denied based on meal time settings and daily limits

### Viewing Access Logs

1. Navigate to "Access Log" from the sidebar
2. View all granted access entries
3. Use the search bar to filter by student ID or name
4. View daily meal statistics

### Configuring Settings

1. Go to Settings page
2. **Meal Times & Limits**: Set breakfast, lunch, and dinner time ranges, and daily meal limit
3. **Admin Credentials**: Change admin username and password
4. **Sound Settings**: Customize access granted/denied sounds

## Building Executable

To create a standalone executable using PyInstaller:

```bash
pyinstaller FaceRecognizer.spec
```

The executable will be created in the `dist/` folder.

## Configuration

- Meal times are configured in Settings (default: Breakfast 07:00-09:00, Lunch 12:00-14:00, Dinner 18:00-20:00)
- Daily meal limit is configurable (default: 1 meal per day)
- Face recognition tolerance can be adjusted in `ui/home_page.py` (default: 0.6)

## Notes

- The application stores data in the user's AppData directory (Windows) or equivalent on other platforms
- Face images and database files are stored locally
- Access logs are cleared daily at midnight
- Make sure you have proper lighting for accurate face recognition

## Troubleshooting

### Camera not detected
- Ensure your webcam is connected and not being used by another application
- Check camera permissions in your system settings
- Try changing the camera index in the code (default is 0)

### Face recognition not working
- Ensure good lighting conditions
- Make sure students have multiple clear face images captured
- Check that face images are properly saved in the known_faces directory

### Database errors
- Ensure write permissions in the application data directory
- Check if database file is not corrupted
- Try deleting the database file to reset (will lose all data)

## License

[Specify your license here]

## Contributing

[Add contribution guidelines if needed]

## Support

For issues and questions, please open an issue on GitHub.

