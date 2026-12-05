import zipfile
import socket
import json
import os
import sys
import tempfile
import argparse
import errno
import requests

url = "https://raw.githubusercontent.com/User1x5/Openshare/main/default.json"

version = "0.3"  ## I skipped a freaking version since i forgot to change this
name = "OpenShare"  # will change this to bakashare april fools

config = {}  # To shut pyright up, W copilot for agreeing with me

if os.path.isfile("default.json"):
    try:
        with open("default.json", "r") as file:
            config = json.load(file)

    except json.JSONDecodeError:
        print("The default.json is invalid!")
        print("Would you like to replace it by the defaults from github?")
        choice = input("Y/n: ")
        if choice.lower() == "y":
            print("Cloning from github...")
            response = requests.get(url)
            response.raise_for_status()
            with open("default.json", "wb") as file:
                file.write(response.content)

            with open("default.json", "r") as file:
                config = json.load(file)

            print("Done!")

        else:  # Continue since im too lazy to do input validation
            print("No")
            print("Cannot continue since default.json is needed for the script. Bye!")
            sys.exit()
            print("no one will ever see this print.")  # easter egg

else:
    print("default.json Not found!")
    print("Would you like to replace it by the defaults from github?")
    choice = input("Y/n: ")
    if choice.lower() == "y":
        print("Cloning from github...")
        response = requests.get(url)
        response.raise_for_status()
        with open("default.json", "wb") as file:
            file.write(response.content)

        with open("default.json", "r") as file:
            config = json.load(file)

        print("Done!")


required = ["tcp_port", "fallback_port"]
print("Validating configuration...")
if (
    all(key in config for key in required)
    and len(str(config["tcp_port"])) < 5
    and len(str(config["fallback_port"])) < 5
):
    print("Valid config, continue.")

else:
    print("Invalid config! Exception:")
    if not config["tcp_port"] and not config["fallback_port"]:
        print("Missing values: tcp_port and fallback_port")

    elif not config["tcp_port"]:
        print("Missing tcp_port")

    elif not config["fallback_port"]:
        print("Missing fallback_port")

    elif len(str(config["tcp_port"])) > 4:
        print("tcp_port Is more digits than 4")

    elif len(str(config["fallback_port"])) > 4:
        print("fallback_port Is more digits than 4")

    # Did the 4 digit limit because i didnt really want
    # For the whole script to start tumbling and also since
    # i dont like 6 or 5 digit ports neither i like 6
    tcp_port = 0000
    sys.exit()

print("Exporting configs.")

tcp_port = config["tcp_port"]
fallback = config["fallback_port"]
DEBUG = config["debug"]
fallbacktg = False

if DEBUG:
    print(
        "Warning: debug is enabled! Disable if youre definetely not making a fork or not a dev or not a geek that wants to read everything"
    )


def debug(message):
    if DEBUG:
        print(f"[DEBUG] {message}", flush=True)


# idk why did i skipped 6

print(name, version)


def menu():
    global tcp_port
    global fallbacktg
    global DEBUG
    print("""
    [1] Send something
    [2] Receive something
    [3] Settings
    [4] About
    [5] Exit
    [7] Toggle fallback port
    """)

    choice = input("Select an option: ")

    if choice == "1":
        print("Send mode selected!")
        send(None)

    elif choice == "2":
        print("Receive mode selected!")
        receive()

    elif choice == "3":
        print("Settings selected!")

    elif choice == "4":
        print(name, version)  # NO HARD CODING

    elif choice == "5":
        print("Goodbye!")

    elif choice == "6":  # Secret developer option
        print("!")
        DEBUG = True

    elif choice == "7":
        fallbacktg = not fallbacktg
        print("Fallback enabled" if fallbacktg else "Fallback disabled")
        print("New port: ", fallback if fallbacktg else config["tcp_port"])
        print(
            "Tip: if connection refuses during a transfer make sure both ports are the same on each device"
        )
        if fallbacktg:
            tcp_port = fallback

        else:
            tcp_port = config["tcp_port"]

    else:
        print("Invalid option!")


def receive():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("0.0.0.0", tcp_port))
    server.listen()

    debug(f"Listening on 0.0.0.0:{tcp_port}")
    print("OpenShare is ready to receive!")

    connection, address = server.accept()
    debug(f"TCP connection accepted from {address}")
    print("Connected to:", address[0])

    try:
        debug("Waiting for transfer header...")
        recvbytes = connection.recv(1024)
        debug(f"Received {len(recvbytes)} header bytes")

        if not recvbytes:
            debug("Connection closed before header arrived")
            return

        recvstring = recvbytes.decode()
        rheader = json.loads(recvstring)
        debug(f"Parsed header: {rheader}")

        total = rheader["size"]
        filename = os.path.basename(rheader["filename"])

        print(f"Header received! total bytes: {total}, Name: {filename}")

        sel = input("Do you want to accept the transfer? (Y/N) > ").strip().lower()
        while sel not in ["y", "n"]:
            print("Invalid option. Please input again.")
            sel = input("Do you want to accept the transfer? (Y/N) > ").strip().lower()

        if sel == "n":
            debug("User rejected transfer; sending NO")
            print("Transfer rejected!")
            connection.sendall(b"NO")
            return

        debug("User accepted transfer; sending OK")
        connection.sendall(b"OK")
        debug("Acceptance response sent; waiting for file data")

        received = 0
        last_reported = 0
        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=".", prefix=f".{filename}.", delete=False
            ) as file:
                temp_path = file.name
                debug(f"Writing incoming data to temporary file: {temp_path}")

                while received < total:
                    chunk = connection.recv(min(1024, total - received))

                    if not chunk:
                        debug(f"Connection ended early at {received}/{total} bytes")
                        print("Transfer interrupted!")
                        return

                    file.write(chunk)
                    received += len(chunk)

                    if received - last_reported >= 1024 * 1024:
                        debug(f"Transfer progress: {received}/{total} bytes")
                        last_reported = received

            os.replace(temp_path, filename)
            temp_path = None
        finally:
            if temp_path is not None and os.path.exists(temp_path):
                os.remove(temp_path)
                debug("Removed incomplete temporary file")

        debug(f"Received all {received} bytes")
        print("File successfully received")

        if rheader["type"] == "folder":
            print("Folder transferred")
            with zipfile.ZipFile(filename, "r", zipfile.ZIP_DEFLATED) as archive:
                cachefilename = filename.split(".")[0]
                newname = cachefilename + "_opensharefolder"
                archive.extractall(path=newname)
                print("Folder decompressed in the current dir at ", newname)

        print("All done! Thanks for using OpenShare!")

    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError) as error:
        debug(f"Receiver error: {type(error).__name__}: {error}")
        print("Receive error:", error)

    finally:
        debug("Closing receiver connection and server socket")
        connection.close()
        server.close()


def send(args):
    global tcp_port
    if args:  # I HATE IT THAT I MiGHT HAVE TO TRANSFER EVERYTHING FROM ERROR HANDLING TO FALLBACK TO THE ACTUAL SEND NNNNANANAJNSJANJANAJNAJANJANJANJANJANAJNAJANJANAKNAKNANJKANJAKNAJKANAKNAKNAKJNJKANAKJANKANAKJNAKANAKNJANAKJ
        if os.path.isfile(args.file):
            print("Send")
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            size = os.path.getsize(args.file)
            type = "file" if os.path.isfile(args.file) else "folder"
            header = {
                "size": size,
                "filename": os.path.basename(args.file),
                "type": type,
            }
            jheader = json.dumps(header)
            fallbacktried = False
            while True:
                try:
                    client.connect((args.ip, tcp_port))  # pyright: ignore
                    print("Connected, sending header...")
                    client.sendall(jheader.encode())
                    print("Waiting for transfer acceptance...")
                    response = client.recv(2)
                    if response.decode() == "OK":
                        print("Transfer accepted, sending file now.")
                        with open(args.file, "rb") as sfile:
                            while chunk := sfile.read(1024):
                                client.sendall(chunk)

                        print("Finished sending")
                        client.close()
                        break

                    else:
                        print("Transfer rejected :c")
                        client.close()
                        break

                except ConnectionRefusedError:
                    client.close()
                    print("Host not on receiver or port was blocked!")

                    if fallbacktried == False:
                        print("retrying with fallback..")
                        tcp_port = fallback
                        fallbacktried = True
                        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    else:
                        print(
                            "Unable to fix, already tried fallback. Please make sure the host is on receiver or a firewall isnt blocking the port ",
                            config["tcp_port"],
                            " or ",
                            config["fallback_port"],
                        )
                        break

                except OSError as error:
                    if error.errno == errno.EADDRINUSE:
                        print("Address in use!")
                        print(
                            "Please select option 7 in menu to fallback to another port, in case this doesnt work, change the default.json's fallback or tcp_port on both devices"
                        )

                    else:
                        print("Uh oh, i dont even know what happened")
                        print("OSERROR: ", error)
                        print(
                            "Please open a github issue if this isnt documented on the socket docs."
                        )

        else:
            print("Folder")
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            print("WIP: Error handling is not included")
            with zipfile.ZipFile(
                "opensharefoldy.zip", "w", zipfile.ZIP_DEFLATED
            ) as archive:
                for root, dirs, files in os.walk(args.file):
                    for filename in files:
                        filepath = os.path.join(root, filename)
                        archive.write(filepath)

            foldersize = os.path.getsize("opensharefoldy.zip")

            realname = os.path.basename(args.file)

            print("Attempting connection")
            try:
                client.connect((args.ip, tcp_port))
                print("Connected, preparing...")
                header = {"size": foldersize, "filename": realname, "type": "folder"}
                jheader = json.dumps(header)
                bheader = jheader.encode()
                client.sendall(bheader)
                print("Waiting for OK")
                response = client.recv(2)
                if response.decode() == "OK":
                    print("Sending full file.")
                    with open("opensharefoldy.zip", "rb") as sfile:
                        while chunk := sfile.read(1024):
                            client.sendall(chunk)

                    print("Transfer succesful")

                else:
                    print("Transfer rejected :C")
                    client.close()
                    sys.exit()
                    print(
                        "01010100 01101000 01100101 01110010 01100101 01110011 00100000 01101110 01101111 00100000 01110011 01100101 01100011 01110010 01100101 01110100 00001010 01100010 01110101 01110100 00100000 01101001 00100000 01110111 01100001 01101110 01110100 01100101 01100100 00100000 01110100 01101111 00100000 01110100 01100101 01101100 01101100 00100000 01111001 01101111 01110101 00100000 01110100 01101000 01100001 01110100 00100000 01101001 01101101 00100000 01110100 01101001 01110010 01100101 01100100 00100000 01101111 01100110 00100000 01100110 01110010 01100101 01100001 01101011 01101001 01101110 01100111 00100000 01100110 01101001 01111000 01101001 01101110 01100111 00100000 01100010 01110101 01100111 01110011"
                    )

            except ConnectionRefusedError:
                print("connectionrefusederror placeholder")
                client.close()

            except OSError:
                print("placeholder")
                client.close()

    else:
        print("Which type of file to send?")
        print("1: File")
        print("2: Folder")
        sel = input("> ")

        if sel == "1":
            ipaddr = input("Receiver IP address: ")
            filename = input("File to send: ")

            if not os.path.isfile(filename):
                print("File not found!")
                return

            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            size = os.path.getsize(filename)
            header = {
                "size": size,
                "filename": os.path.basename(filename),
                "type": "file",
            }
            jheader = json.dumps(header)

            try:
                debug(f"Connecting to {ipaddr}:{tcp_port}")  # pyright: ignore
                client.connect((ipaddr, tcp_port))  # pyright: ignore
                debug("Connected; sending file header")
                client.sendall(jheader.encode())
                debug(
                    f"Header sent ({len(jheader.encode())} bytes); waiting for response"
                )

                response = client.recv(2)
                debug(f"Received acceptance response: {response!r}")

                if response == b"OK":
                    print("Accepted, sending now.")
                    sent = 0
                    with open(filename, "rb") as file:
                        while chunk := file.read(1024):
                            client.sendall(chunk)
                            sent += len(chunk)
                    debug(f"Finished sending {sent}/{size} bytes")
                    print("Transfer sent!")
                else:
                    debug("Receiver did not send OK")
                    print("Receiver rejected the transfer.")

            except OSError as error:
                debug(f"Sender error: {error}")
                print("Connection error:", error)

            finally:
                debug("Closing sender socket")
                client.close()

        elif sel == "2":
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            ipaddr = input("Receiver IP: ")
            foldy = input("Folder to send: ")

            if not os.path.isdir(foldy):
                print("Folder not found!")
                client.close()
                return

            with zipfile.ZipFile(
                "opensharefoldy.zip", "w", zipfile.ZIP_DEFLATED
            ) as archive:
                for root, dirs, files in os.walk(foldy):
                    for filename in files:
                        filepath = os.path.join(root, filename)
                        archive.write(filepath)

            size = os.path.getsize("opensharefoldy.zip")
            print("Fetching receiver")

            try:
                debug(f"Connecting to {ipaddr}:{tcp_port}")
                client.connect((ipaddr, tcp_port))
                debug("Connected; sending folder header")

                header = {
                    "filename": os.path.basename(foldy),
                    "size": size,
                    "type": "folder",
                }
                jheader = json.dumps(header)
                client.sendall(jheader.encode())
                debug(
                    f"Folder header sent ({len(jheader.encode())} bytes); waiting for response"
                )

                print("Waiting for OK...")
                response = client.recv(2)
                debug(f"Received acceptance response: {response!r}")

                if response == b"OK":
                    print("Receiver accepted, sending.")
                    sent = 0
                    with open("opensharefoldy.zip", "rb") as folder:
                        while chunk := folder.read(1024):
                            client.sendall(chunk)
                            sent += len(chunk)
                    debug(f"Finished sending {sent}/{size} bytes")
                    print("Folder transfer sent!")
                else:
                    debug("Receiver did not send OK")
                    print("Receiver canceled transfer")

            except OSError as error:
                debug(f"Folder sender error: {error}")
                print("Something went wrong! Error: ", error)

            finally:
                debug("Closing folder sender socket")
                client.close()


parser = argparse.ArgumentParser()
parser.add_argument("-f", "--file")
parser.add_argument("-i", "--ip")

args = parser.parse_args()

if args.file or args.ip:
    if args.file and args.ip:
        print("-- Argument mode")
        send(args)

    else:
        print("Missing argument: ", "-f / --file" if not args.file else "-i / --ip")
        sys.exit()

else:
    while True:
        menu()
