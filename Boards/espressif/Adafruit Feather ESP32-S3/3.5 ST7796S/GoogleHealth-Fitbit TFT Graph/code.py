# SPDX-FileCopyrightText: 2026 DJDevon3
# SPDX-License-Identifier: MIT
# Coded with Circuit Python 11 aided by ChatGPT
""" GoogleHealth (Fitbit) API Graph on TFT Display """

import os
import board
import json
import time
import adafruit_ntp
import rtc
import displayio
import terminalio
import microcontroller
import wifi
import adafruit_connection_manager
import digitalio
import storage
from fourwire import FourWire
import adafruit_sdcard
from adafruit_bitmapsaver import save_pixels
from adafruit_bitmap_font import bitmap_font
import adafruit_imageload
from circuitpython_st7796s import ST7796S
from circuitpython_xpt2046 import Touch
from adafruit_display_text import label
from adafruit_displayio_layout.widgets.cartesian import Cartesian
import adafruit_requests

displayio.release_displays()

DISPLAY_WIDTH = 480
DISPLAY_HEIGHT = 320
DISPLAY_ROTATION = 180

# Initialize 3.5" ST7796S TFT Display
spi = board.SPI()
tft_cs = board.D9
tft_dc = board.D10
tft_rst = board.A3
sd_cs = board.D5
ts_cs = board.D6

display_bus = FourWire(spi, command=tft_dc, chip_select=tft_cs, reset=tft_rst)
display = ST7796S(
    display_bus,
    width=DISPLAY_WIDTH,
    height=DISPLAY_HEIGHT,
    rotation=DISPLAY_ROTATION)
display.auto_refresh = False

# Touch calibration
TOUCH_X_MIN = 150
TOUCH_X_MAX = 2000
TOUCH_Y_MIN = 150
TOUCH_Y_MAX = 2000

touch = Touch(
    spi=spi,
    cs=ts_cs,
    width=DISPLAY_WIDTH,
    height=DISPLAY_HEIGHT,
    rotation=DISPLAY_ROTATION,
    x_min=TOUCH_X_MIN,
    x_max=TOUCH_X_MAX,
    y_min=TOUCH_Y_MIN,
    y_max=TOUCH_Y_MAX,
)

# STREAMER WARNING: private data will be viewable while debug True
debug = False  # Set True for full debug view

# No graph from midnight to 00:15 due to lack of 15 values.
# Debug midnight to display something else in this time frame.
midnight_debug = False

wifi_ssid = os.getenv("CIRCUITPY_WIFI_SSID")
wifi_pw = os.getenv("CIRCUITPY_WIFI_PASSWORD")

# Time between API refreshes
# 300 = 5 mins, 900 = 15 mins, 1800 = 30 mins, 3600 = 1 hour
sleep_time = 900

# Initalize Wifi, Socket Pool, Request Session
pool = adafruit_connection_manager.get_radio_socketpool(wifi.radio)
ssl_context = adafruit_connection_manager.get_radio_ssl_context(wifi.radio)
requests = adafruit_requests.Session(pool, ssl_context)


# --- Google Developer Account & oAuth App Required: ---
# Ensure these are in settings.toml
# Fitbit_ClientID = "YourAppClientID"
# Fitbit_Token = "Long 256 character string (SHA-256)"
# Fitbit_First_Refresh_Token = "64 character string"
# Fitbit_UserID = "UserID authorizing the ClientID"

GoogleHealth_ClientID = os.getenv("GoogleHealth_ClientID")
GoogleHealth_Client_Secret = os.getenv("GoogleHealth_Client_Secret")
GoogleHealth_First_Refresh_Token = os.getenv("GoogleHealth_First_Refresh_Token")
GoogleHealth_UserID = os.getenv("GoogleHealth_UserID")
if not GoogleHealth_ClientID:
    raise RuntimeError("GoogleHealth_ClientID is missing!")

if not GoogleHealth_Client_Secret:
    raise RuntimeError("GoogleHealth_Client_Secret is missing!")

if not GoogleHealth_First_Refresh_Token:
    raise RuntimeError("GoogleHealth_First_Refresh_Token is missing!")


# ---------------------------------------
# GOOGLE HEALTH REFRESH TOKEN INITIALIZATION
# TEMPORARILY FORCE SETTINGS.TOML TOKEN
# ---------------------------------------
if debug:
    print("\n------- NVM TOKEN INITIALIZATION -------")

# Read NVM for diagnostic purposes only
nvm_data = microcontroller.nvm[:]
nvm_capacity = len(microcontroller.nvm)

if debug:
    print("NVM Capacity:", nvm_capacity)
    print("NVM Contents Length:", len(nvm_data))

# Find existing null terminator
token_end = nvm_data.find(b'\0')

if debug:
    print(f"Null Terminator Position: {token_end}")
    # Report whether an old token exists, without using it
    if token_end > 0:
        print("Old NVM Token Detected: YES")
        print(f"Old NVM Token Length: {token_end}")
    else:
        print("Old NVM Token Detected: NO")

# FORCE the newly authorized Google Health token
Refresh_Token = GoogleHealth_First_Refresh_Token

if debug:
    print("Selected Token Source: settings.toml")
    print(f"Selected Token Length: {len(Refresh_Token)}")
    print("Using NVM Token: NO")
    print("----------------------------------------")

def time_calc(input_time):
    """Converts seconds to minutes/hours/days"""
    if input_time < 60:
        return f"{input_time:.0f} seconds"
    if input_time < 3600:
        return f"{input_time / 60:.0f} minutes"
    if input_time < 86400:
        return f"{input_time / 60 / 60:.0f} hours"
    return f"{input_time / 60 / 60 / 24:.1f} days"

def days_from_civil(year, month, day):
    year -= month <= 2
    era = year // 400
    yoe = year - era * 400
    doy = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(days):
    days += 719468
    era = days // 146097
    doe = days - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    year = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + (3 if mp < 10 else -9)
    year += month <= 2
    return year, month, day


def nth_sunday(year, month, occurrence):
    first_weekday = (days_from_civil(year, month, 1) + 4) % 7
    first_sunday = 1 + ((7 - first_weekday) % 7)
    return first_sunday + (occurrence - 1) * 7


def convert_to_eastern(utc_timestamp):
    """
    Convert UTC ISO timestamp to Eastern Time.
    Automatically handles EST and EDT.

    Returns separate date and time strings.
    """

    year = int(utc_timestamp[0:4])
    month = int(utc_timestamp[5:7])
    day = int(utc_timestamp[8:10])
    hour = int(utc_timestamp[11:13])
    minute = int(utc_timestamp[14:16])
    second = int(utc_timestamp[17:19])

    # US daylight-saving transition dates
    dst_start = nth_sunday(year, 3, 2)
    dst_end = nth_sunday(year, 11, 1)

    # DST starts at 07:00 UTC
    # DST ends at 06:00 UTC
    dst = (
        (3 < month < 11)
        or (month == 3 and (
            day > dst_start or
            (day == dst_start and hour >= 7)
        ))
        or (month == 11 and (
            day < dst_end or
            (day == dst_end and hour < 6)
        ))
    )

    offset = 4 if dst else 5

    # Convert UTC timestamp to seconds from Unix epoch
    utc_seconds = (
        days_from_civil(year, month, day) * 86400
        + hour * 3600
        + minute * 60
        + second
    )

    # Apply Eastern offset
    eastern_seconds = utc_seconds - offset * 3600

    local_days = eastern_seconds // 86400
    local_seconds = eastern_seconds % 86400

    local_year, local_month, local_day = civil_from_days(local_days)

    local_hour = local_seconds // 3600
    local_minute = (local_seconds % 3600) // 60

    activities_timestamp = "{:04}-{:02}-{:02}".format(
        local_year, local_month, local_day
    )

    activities_latest_heart_time = "{:02}:{:02}".format(
        local_hour, local_minute
    )

    return activities_timestamp, activities_latest_heart_time

def epoch_to_utc(epoch):
    days = epoch // 86400
    seconds = epoch % 86400

    year, month, day = civil_from_days(days)

    hour = seconds // 3600
    minute = (seconds % 3600) // 60
    second = seconds % 60

    return "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z".format(
        year, month, day, hour, minute, second
    )

def utc_to_epoch(timestamp):
    year = int(timestamp[0:4])
    month = int(timestamp[5:7])
    day = int(timestamp[8:10])
    hour = int(timestamp[11:13])
    minute = int(timestamp[14:16])
    second = int(timestamp[17:19])

    return (
        days_from_civil(year, month, day) * 86400
        + hour * 3600
        + minute * 60
        + second
    )

def get_time_axis_ticks(start_epoch):
    """
    Generate X-axis labels every 2 hours.
    Uses Eastern time and automatically follows EST/EDT.
    Each graph interval represents 15 minutes.
    Labels use 24-hour HHMM format.
    """
    ticks = []

    start_utc = epoch_to_utc(start_epoch)
    start_date, start_time = convert_to_eastern(start_utc)

    start_minute = int(start_time[3:5])

    seconds_into_hour = start_minute * 60
    first_tick = (
        start_epoch
        + ((3600 - seconds_into_hour) % 3600)
    )

    tick_epoch = first_tick
    end_epoch = start_epoch + 86400

    while tick_epoch < end_epoch:
        tick_utc = epoch_to_utc(tick_epoch)
        tick_date, tick_time = convert_to_eastern(tick_utc)

        tick_hour = int(tick_time[0:2])

        # Display every 2 hours: 0000, 0200, 0400, etc.
        if tick_hour % 2 == 0:
            x_position = (tick_epoch - start_epoch) / 900

            if 0 <= x_position <= 95:
                ticks.append((
                    int(x_position),
                    tick_time[0:2] + "00"
                ))

        tick_epoch += 3600
    return ticks

goodtimes16 = bitmap_font.load_font("/fonts/GoodTimesRg-Regular-16.bdf")
arial16 = bitmap_font.load_font("/fonts/Arial-16.bdf")

# Quick Colors for Labels
BLACK = 0x000000
BLUE = 0x0000FF
CYAN = 0x00FFFF
GRAY = 0x8B8B8B
GREEN = 0x00FF00
LIGHTBLUE = 0x90C7FF
MAGENTA = 0xFF0090
ORANGE = 0xFFA500
PINK = 0xFFC0CB
PURPLE = 0x800080
RED = 0xFF0000
WHITE = 0xFFFFFF
YELLOW = 0xFFFF00


def make_my_label(
    font=None, anchor_point=None, anchored_position=None, scale=None, color=None
):
    """Shortens labels to 1 liners (any argument optional)"""
    func_label = label.Label(font) if font is not None else label.Label()
    if anchor_point is not None:
        func_label.anchor_point = anchor_point
    if anchored_position is not None:
        func_label.anchored_position = anchored_position
    if scale is not None:
        func_label.scale = scale
    if color is not None:
        func_label.color = color
    return func_label


DH = DISPLAY_HEIGHT
DW = DISPLAY_WIDTH
TERM = terminalio.FONT
activity_status = make_my_label(arial16, (0.5, 0.0), (DW / 2, 30), 1)
error_label = make_my_label(TERM, (0.5, 0.5), (DW / 2, DH / 2), 2, WHITE)
date_label = make_my_label(arial16, (0.0, 0.0), (5, 5), 1, WHITE)
time_label = make_my_label(arial16, (0.0, 0.0), (5, 30), 1, WHITE)
midnight_label = make_my_label(TERM, (0.0, 0.0), (5, 40), 1, WHITE)
watch_name_label = make_my_label(arial16, (0.5, 0.0), (DW / 2, 5), 1, WHITE)
watch_bat_label = make_my_label(arial16, (1.0, 0.0), (DW - 20, 5), 1)
watch_bat_shadow = make_my_label(arial16, (1.0, 0.0), (DW - 19, 6), 1, WHITE)
pulse_label = make_my_label(TERM, (0.5, 0.0), (344, 200), 2, PINK)

def bar_color(heart_rate):
    """ Range Mapping with Text Color & Status Output"""
    color_mapping = {
        (float("-inf"), 50): (RED, "Dangerously Low"),
        (50, 55): (BLUE, "Concerningly Low"),
        (55, 75): (LIGHTBLUE, "Sleeping"),
        (75, 85): (CYAN, "Relaxing"),
        (85, 105): (GREEN, "Awake"),
        (105, 120): (YELLOW, "Active"),
        (120, 135): (ORANGE, "Very Active"),
        (135, float("inf")): (MAGENTA, "Exertion"),
    }
    for heart_range, (color, status) in color_mapping.items():
        if heart_range[0] <= heart_rate < heart_range[1]:
            heart_rate_color = color
            activity_status.color = color
            activity_status.text = status
            break
    return heart_rate_color

# Battery Icon
sprite_sheet2, palette = adafruit_imageload.load(
    "/icons/vbat_spritesheet.bmp", bitmap=displayio.Bitmap, palette=displayio.Palette
)
sprite = displayio.TileGrid(
    sprite_sheet2, pixel_shader=palette,
    width=1, height=1, tile_width=11, tile_height=20
)
sprite_group = displayio.Group(scale=1)
sprite_group.append(sprite)
sprite_group.x = 470
sprite_group.y = 2

# Google Icon
sprite_sheet, palette = adafruit_imageload.load(
    "icons/Fitbit_Logo.bmp",
    bitmap=displayio.Bitmap,
    palette=displayio.Palette,
)
palette.make_transparent(0)
fitbit_icon = displayio.TileGrid(
    sprite_sheet,
    pixel_shader=palette,
    x=5,
    y=5,
    width=1,
    height=1,
    tile_width=112,
    tile_height=32,
    default_tile=0,
)


# Create subgroups (layers)
text_group = displayio.Group()
plot_group = displayio.Group()
midnight_group = displayio.Group()
main_group = displayio.Group()

# Add subgroups to main group
main_group.append(plot_group)
main_group.append(text_group)
main_group.append(midnight_group)

# Append labels to subgroups (sublayers)
text_group.append(date_label)
text_group.append(time_label)
text_group.append(pulse_label)
text_group.append(error_label)
text_group.append(watch_name_label)
midnight_group.append(fitbit_icon)
midnight_group.append(watch_bat_shadow)
midnight_group.append(watch_bat_label)
midnight_group.append(sprite_group)
midnight_group.append(midnight_label)
midnight_group.append(activity_status)

# Combine and Show
display.root_group = main_group


# Authenticates Client ID & Token to POST
GoogleHealth_oauth_header = {"Content-Type": "application/x-www-form-urlencoded"}
GoogleHealth_Token_URL = "https://oauth2.googleapis.com/token"

while True:
    # Connect to Wi-Fi
    board_uptime = time.monotonic()
    print("\n===============================")
    print("Connecting to WiFi...")
    while not wifi.radio.ipv4_address:
        try:
            wifi.radio.connect(wifi_ssid, wifi_pw)
        except ConnectionError as e:
            print("Connection Error:", e)
            print("Retrying in 10 seconds")
            continue
    print("Connected!\n")

    ntp = adafruit_ntp.NTP(
        pool,
        tz_offset=0,
        cache_seconds=3600
    )
    rtc.RTC().datetime = ntp.datetime
    if debug:
        print("NTP Clock Synchronized:", rtc.RTC().datetime)

    try:
        if debug:
            print("\n-----Token Refresh POST Attempt -------")
        GoogleHealth_oauth_refresh_token = (
            f"client_secret={GoogleHealth_Client_Secret}"
            f"&grant_type=refresh_token"
            f"&refresh_token={Refresh_Token}"
            f"&client_id={GoogleHealth_ClientID}"
        )

        # ----------------------------- POST FOR REFRESH TOKEN -----------------------
        token_debug = False  # Set True will show all sensitive tokens
        if token_debug:
            print("------- Token Refresh Debug -------")
            print(f"Token URL: {GoogleHealth_Token_URL}")
            print(f"Client Secret: {GoogleHealth_Client_Secret}")
            print(f"Client Secret Length: {len(str(GoogleHealth_Client_Secret))}")
            print(f"Refresh Token: {Refresh_Token}")
            print(f"Refresh Token Length: {len(str(Refresh_Token))}")
            print(f"Client ID: {GoogleHealth_ClientID}")
            print(f"Client ID Length: {len(str(GoogleHealth_ClientID))}")
            print(f"POST BODY: {GoogleHealth_oauth_refresh_token}")
            print("-----------------------------------")
        # TOKEN REFRESH POST
        try:
            GoogleHealth_oauth_refresh_POST = requests.post(
                url=GoogleHealth_Token_URL,
                data=GoogleHealth_oauth_refresh_token,
                headers=GoogleHealth_oauth_header,
            )
        except adafruit_requests.OutOfRetries as ex:
            print(f"OutOfRetries: {ex}")
            break
        try:
            GH_refresh_oauth_json = GoogleHealth_oauth_refresh_POST.json()
            if debug:
                print("------- GOOGLE OAUTH RESPONSE -------")
                print("HTTP Status:", GoogleHealth_oauth_refresh_POST.status_code)
                print("Response Keys:", list(GH_refresh_oauth_json.keys()))
                if "error" in GH_refresh_oauth_json:
                    print("OAuth Error:", GH_refresh_oauth_json.get("error"))
                    print("OAuth Description:",
                          GH_refresh_oauth_json.get("error_description"))
                print("-------------------------------------")

            # Check whether Google returned an access token
            GoogleHealth_new_token = GH_refresh_oauth_json.get("access_token")

            if not GoogleHealth_new_token:
                print("ERROR: Google did not return an access token.")
                time.sleep(300)
                continue

            GoogleHealth_access_token = GoogleHealth_new_token

            # ---------------------------------------
            # SAVE REPLACEMENT GOOGLE REFRESH TOKEN
            # ---------------------------------------

            new_refresh_token = GH_refresh_oauth_json.get(
                "refresh_token"
            )

            if new_refresh_token:

                print("Replacement refresh token received.")

                # Convert token to bytes and append null terminator
                nvmtoken = new_refresh_token.encode("utf-8") + b"\0"

                nvm_capacity = len(microcontroller.nvm)

                print(f"NVM Capacity: {nvm_capacity}")
                print(f"New Token Length: {len(new_refresh_token)}")
                print(f"New Token Bytes: {len(nvmtoken)}")

                if len(nvmtoken) > nvm_capacity:

                    print("ERROR: Token exceeds NVM capacity!")

                else:

                    try:
                        # Clear old contents before writing replacement
                        microcontroller.nvm[:] = b"\0" * nvm_capacity

                        # Write replacement token
                        microcontroller.nvm[0:len(nvmtoken)] = nvmtoken

                        # Read back stored bytes
                        verify_token = microcontroller.nvm[
                            0:len(nvmtoken)
                        ]

                        if verify_token == nvmtoken:

                            Refresh_Token = new_refresh_token

                            print("NVM Write: SUCCESS")
                            print("Stored Token Length:", len(Refresh_Token))
                            print("NVM Verification: SUCCESS")

                        else:

                            print("NVM Verification: FAILED")

                    except (OSError, ValueError) as e:

                        print("NVM Write Error:", e)

            else:

                print("No replacement refresh token received.")
                print("Keeping existing refresh token.")

            # Retrieve remaining access token information
            GH_token_expiration = GH_refresh_oauth_json.get("expires_in")
            GoogleHealth_scope = GH_refresh_oauth_json.get("scope")
            GoogleHealth_token_type = GH_refresh_oauth_json.get("token_type")

            if debug:
                print(f"Token Expires In: {GH_token_expiration}")
                print(f"Scope: {GoogleHealth_scope}")
                print(f"Token Type: {GoogleHealth_token_type}")

        except (KeyError) as e:
            print("Key Error:", e)
            print("Expired token, invalid permission, or (key:value) pair error.")
            time.sleep(300)
            continue

        # ----------------------------- GET DATA -------------------------------------
        # Now that we have POST response with next access token we can GET for data
        # Access tokens will "keep alive" your main refresh token
        # GoogleHealth access token expires in 8 hours unless refreshed!
        # Request the last 24 completed hours in 15-minute intervals.
        # NTP has already synchronized the board RTC to UTC above.

        current_epoch = int(time.time())

        # Align the endpoint to the most recently completed 15-minute boundary.
        end_epoch = (current_epoch // 900) * 900
        start_epoch = end_epoch - 86400

        start_utc = epoch_to_utc(start_epoch)
        end_utc = epoch_to_utc(end_epoch)

        GoogleHealth_header = {
            "Authorization": "Bearer " + GoogleHealth_access_token,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        GOOGLE_HEART_RATE_URL = (
            "https://health.googleapis.com/v4/users/me/"
            "dataTypes/heart-rate/dataPoints:rollUp"
        )

        rollup_request = {
            "range": {
                "startTime": start_utc,
                "endTime": end_utc,
            },
            "windowSize": "900s",
            "pageSize": 100,
            "dataSourceFamily": (
                "users/me/dataSourceFamilies/google-wearables"
            ),
        }

        start_date, start_time = convert_to_eastern(start_utc)
        end_date, end_time = convert_to_eastern(end_utc)
        print("\nRequesting Google Health 24-Hour Heart Rate Data")
        print(f"From: {start_date} {start_time} to: {end_date} {end_time}")

        # Exactly 96 fifteen-minute intervals.
        heart_15min_values = [None] * 96
        heart_15min_min = [None] * 96
        heart_15min_max = [None] * 96
        heart_15min_times = [None] * 96

        page_token = None

        while True:
            if page_token:
                rollup_request["pageToken"] = page_token

            heart_response = requests.post(
                url=GOOGLE_HEART_RATE_URL,
                headers=GoogleHealth_header,
                data=json.dumps(rollup_request),
            )
            if debug:
                print("HTTP Status:", heart_response.status_code)

            GH_json = heart_response.json()
            heart_response.close()

            if heart_response.status_code != 200:
                print("Google Health API Error:")
                print(GH_json)
                break

            rollup_points = GH_json.get("rollupDataPoints", [])

            if debug:
                print("Rollup Records Retrieved:", len(rollup_points))

            for point in rollup_points:
                heart_data = point.get("heartRate", {})
                bpm_avg = heart_data.get("beatsPerMinuteAvg")
                bpm_min = heart_data.get("beatsPerMinuteMin")
                bpm_max = heart_data.get("beatsPerMinuteMax")
                sample_time = point.get("startTime", "")
                if bpm_avg is None or not sample_time:
                    continue

                bucket_epoch = utc_to_epoch(sample_time)
                bucket_index = int(
                    (bucket_epoch - start_epoch) // 900
                )

                if 0 <= bucket_index < 96:
                    heart_15min_values[bucket_index] = round(
                        float(bpm_avg)
                    )
                    if bpm_min is not None:
                        heart_15min_min[bucket_index] = round(
                            float(bpm_min)
                        )
                    if bpm_max is not None:
                        heart_15min_max[bucket_index] = round(
                            float(bpm_max)
                        )
                    heart_15min_times[bucket_index] = point.get(
                        "endTime", ""
                    )

            page_token = GH_json.get("nextPageToken")

            if not page_token:
                break

        available_intervals = sum(
            1 for bpm in heart_15min_values
            if bpm is not None
        )
        if debug:
            print("======================================")
            print(f"Expected Intervals: {96}")
            print(f"Available Intervals: {available_intervals}")
            print(f"15-Minute Average BPM: {heart_15min_values}")
            print("======================================")

        # ---------------------------------------
        # GOOGLE HEALTH 24-HOUR HEART RATE TFT GRAPH
        # ---------------------------------------
        if debug:
            print("\nPreparing TFT Graph")
            print("======================================")

        if available_intervals > 0:

            # Collect populated BPM values for graph scaling.
            valid_values = [
                bpm for bpm in heart_15min_values
                if bpm is not None
            ]

            lowest_y = min(valid_values)
            highest_y = max(valid_values)

            graph_min = max(0, lowest_y - 5)
            graph_max = highest_y + 5

            # Find the newest populated interval.
            latest_index = max(
                i for i, bpm in enumerate(heart_15min_values)
                if bpm is not None
            )

            # Get most recent BPM
            latest_bpm = heart_15min_values[latest_index]

            # Update graph color using the latest BPM.
            latest_bpm_color = bar_color(latest_bpm)

            # Use the interval END timestamp.
            latest_timestamp = heart_15min_times[latest_index]

            # Reuse your existing Eastern conversion function.
            activities_timestamp, activities_latest_heart_time = (
                convert_to_eastern(latest_timestamp)
            )

            print(f"Last Sync: {activities_timestamp} {activities_latest_heart_time}")
            print(f"Intervals Available: {available_intervals}")
            print(f"Average BPM: {heart_15min_values}")

            # Update TFT labels.
            date_label.text = activities_timestamp
            time_label.text = activities_latest_heart_time

            midnight_label.text = ""
            error_label.text = ""

            # Create 96-point Cartesian graph.
            my_plane = Cartesian(
                x=30,
                y=60,
                width=DISPLAY_WIDTH - 20,
                height=DISPLAY_HEIGHT - 80,
                xrange=(0, 95),
                yrange=(graph_min, graph_max),
                axes_color=latest_bpm_color,
                pointer_color=PINK,
                axes_stroke=4,
                major_tick_stroke=2,
                subticks=True,
            )

            my_plane.clear_plot_lines()
            plot_group.append(my_plane)

            # ---------------------------------------
            # TFT GRAPH TIME AXIS LABELS
            # ---------------------------------------

            # Generate Eastern-time tick positions
            time_ticks = get_time_axis_ticks(start_epoch)

            # Separate group for time labels
            time_axis_group = displayio.Group()

            # Approximate graph plotting boundaries.
            # Adjust these two values if necessary to align
            # labels with the actual graph X-axis.
            PLOT_LEFT = 60
            PLOT_RIGHT = 468

            # Position below the graph
            TIME_LABEL_Y = 293

            for bucket_x, hour_text in time_ticks:

                # Convert graph X position to screen pixel
                x_pixel = PLOT_LEFT + int(
                    (bucket_x / 95) * (PLOT_RIGHT - PLOT_LEFT)
                )

                # Center the two-character label
                x_pixel -= 12

                hour_label = label.Label(
                    terminalio.FONT,
                    text=hour_text,
                    color=0xFFFFFF,
                    x=x_pixel,
                    y=TIME_LABEL_Y,
                )

                time_axis_group.append(hour_label)

            # Add labels above the background, below later UI elements
            plot_group.append(time_axis_group)

            # Hide background image and icon.
            fitbit_icon.hidden = True

            # Preserve actual 15-minute positions.
            graph_data = [
                (i, bpm)
                for i, bpm in enumerate(heart_15min_values)
                if bpm is not None
            ]

            for x, y in graph_data:
                my_plane.add_plot_line(x, y)
                time.sleep(0.05)
            if debug:
                print(f"Intervals Plotted: {len(graph_data)}")

        else:

            print("No heart-rate measurements returned.")

            fitbit_icon.hidden = False

            activity_status.text = ""
            midnight_label.text = "Waiting for heart-rate data."

            date_label.text = ""
            time_label.text = ""

        device_url = "https://health.googleapis.com/v4/users/me/pairedDevices"
        headers = {
            "Authorization": "Bearer " + GoogleHealth_access_token,
            "Accept": "application/json",
        }

        response = requests.get(device_url, headers=headers)
        if response.status_code == 200:
            device_data = response.json()
            if debug:
                print(f"Full JSON RESPONSE: {device_data}")

            paired_devices = device_data.get("pairedDevices", [])
            if paired_devices:
                device = paired_devices[0]
                device_name = device.get("deviceVersion", "Unknown")
                print(f"Device: {device_name}")
                battery_level = device.get("batteryLevel", None)
                print(f"Battery Level: {battery_level}")
                battery_status = device.get("batteryStatus", "Unknown")
                print(f"Battery Status: {battery_status}")

                watch_name_label.text = device_name
                watch_bat_label.text = str(battery_level) + "%"
                watch_bat_shadow.text = str(battery_level) + "%"

                watch_battery_percent = int(battery_level)
                watch_battery_percent = int(watch_battery_percent)

                if watch_battery_percent >= 90:
                    watch_bat_label.color = GREEN
                    sprite[0] = 0
                elif watch_battery_percent >= 60:
                    watch_bat_label.color = LIGHTBLUE
                    sprite[0] = 1
                elif watch_battery_percent >= 30:
                    watch_bat_label.color = YELLOW
                    sprite[0] = 2
                elif watch_battery_percent >= 15:
                    watch_bat_label.color = RED
                    sprite[0] = 3
                elif watch_battery_percent >= 1:
                    watch_bat_label.color = MAGENTA
                    sprite[0] = 4
                else:
                    sprite[0] = 5
                    watch_bat_label.color = WHITE

                if debug:
                    print(f"Battery: {watch_battery_percent}")
                    print(f"Color: {hex(watch_bat_label.color)}")
                    print(f"Sprite: {sprite[0]}")

        print("\nFinished!")
        print("Board Uptime:", time_calc(time.monotonic()))  # Board Up-Time seconds
        if board_uptime > 86400:
            print("24 Hour Uptime Restart")
            microcontroller.reset()
        else:
            print("Next Update in:", time_calc(sleep_time))
        print("===============================")

    except (ValueError, RuntimeError) as e:
        print("Failed to get data, retrying\n", e)
        time.sleep(60)
        continue

    display.refresh()
    TAKE_SCREENSHOT = False  # Set to True to take a screenshot
    if TAKE_SCREENSHOT:
        # Initialize SD Card & Mount Virtual File System
        SD_CS = board.D5
        cs = digitalio.DigitalInOut(SD_CS)
        sdcard = adafruit_sdcard.SDCard(spi, cs)
        vfs = storage.VfsFat(sdcard)
        storage.mount(vfs, "/sd")
        print("Taking Screenshot... ")
        save_pixels("/sd/Active.bmp", display)
        print("Screenshot Saved")
        storage.umount(vfs)
        print("SD Card Unmounted")  # Do not remove SD card until unmounted
    try:
        plot_group.remove(time_axis_group)
        plot_group.remove(my_plane)
    except (NameError, ValueError, RuntimeError) as e:
        error_label.text = "No data"
        print("Final Exception Failure:\n", e)
        print("Next Update in: ", time_calc(sleep_time))
        print("===============================")
        time.sleep(60)
        pass

    time.sleep(sleep_time)
