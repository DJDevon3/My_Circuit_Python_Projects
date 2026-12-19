# Google Health API V4 (Fitbit Graph)
This is an updated project to the [old Fitbit API Graph](https://github.com/DJDevon3/My_Circuit_Python_Projects/tree/main/Boards/espressif/Unexpected%20Maker%20Feather%20S3/3.5%20TFT%20Featherwing/Fitbit%20API%20Graph) (now deprecated by Google Health)

I have a [learn guide hosted by Adafruit](https://adafruit-playground.com/u/DJDevon3/pages/fitbit-to-googlehealth-api) which explains the Fitbit API changes to Google Health API. It skips the migration development path and goes straight to using Google Health API from the start. 

# There are some nice changes in this version:
- Graphs are now a rolling stream instead of resetting every night at midnight.
- Coordiate bar color changes depending on last most current BPM instead of overall highest
- Retains 24 hours of data points in 15 minute averaged intervals (96 of them)
- Watch battery percentage and icon

## Demonstration TFT Output
![](https://github.com/DJDevon3/My_Circuit_Python_Projects/blob/main/Boards/espressif/Adafruit%20Feather%20ESP32-S3/3.5%20ST7796S/GoogleHealth-Fitbit%20TFT%20Graph/Screenshot.bmp)

## Demonstration REPL/Console Output
```py
Connecting to WiFi...
Connected!

No replacement refresh token received.
Keeping existing refresh token.

Requesting Google Health 24-Hour Heart Rate Data
From: 2026-12-18 09:15 to: 2026-12-19 09:15
Last Sync: 2026-12-19 09:15
Intervals Available: 96
Average BPM: [83, 81, 78, 70, 69, 69, 69, 70, 79, 85, 86, 85, 81, 79, 79, 83, 90, 86, 76, 77, 73, 71, 70, 71, 70, 69, 68, 78, 89, 77, 72, 75, 69, 73, 73, 71, 72, 73, 77, 91, 95, 87, 85, 78, 76, 75, 76, 75, 75, 90, 100, 93, 89, 80, 81, 77, 80, 80, 80, 80, 77, 78, 78, 77, 77, 76, 76, 76, 78, 75, 78, 73, 74, 76, 76, 74, 71, 71, 73, 72, 70, 70, 70, 71, 71, 65, 69, 67, 65, 69, 69, 68, 73, 89, 90, 87]
Device: Charge 5
Battery Level: 62
Battery Status: Medium

Finished!
Board Uptime: 38 minutes
Next Update in: 15 minutes
===============================
Taking Screenshot... 
Screenshot Saved
SD Card Unmounted
```
