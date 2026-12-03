import zipfile
import socket
import json
import os
import sys
import tempfile
import argparse
import errno

version = "0.1"
name = "OpenShare"  # will change this to bakashare april fools

tcp_port = 2763
DEBUG = False


def debug(message):
    if DEBUG:
        print(f"[DEBUG] {message}", flush=True)


print(name, version)


def menu():
    print("""
    [1] Send something
    [2] Receive something
    [3] Settings
    [4] About
    [5] Exit
    """)

    choice = input("Select an option: ")

    if choice == "1":
        print("Send mode selected!")
        send(False)

    elif choice == "2":
        print("Receive mode selected!")
        receive()

    elif choice == "3":
        print("Settings selected!")

    elif choice == "4":
        print(name, version)  # NO HARD CODING

    elif choice == "5":
        print("Goodbye!")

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
    if args:
        if os.path.isfile(args.file) or os.path.isdir(args.file):
            print("Send")
            client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            size = os.path.getsize(args.file)
            type = "file" if os.path.isfile else "zip"
            header = {
                "size": size,
                "filename": os.path.basename(args.file),
                "type": type,
            }
            jheader = json.dumps(header)

            try:
                client.connect((args.ip, tcp_port))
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

            except ConnectionRefusedError:
                print("Host not on receiver or host unreachable!")

            except OSError as error:
                if error.errno == errno.EADDRINUSE:
                    print("Address in use!")
                    print(
                        "If this happens consistently, please modify the tcp_port value on the script to a different port"
                    )

                else:
                    print("Uh oh, i dont even know what happened")
                    print("OSERROR: ", error)
                    print(
                        "Please open a github issue if this isnt documented on the socket docs."
                    )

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
                debug(f"Connecting to {ipaddr}:{tcp_port}")
                client.connect((ipaddr, tcp_port))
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
        send(True)

    else:
        print("Missing argument: ", "-f / --file" if not args.file else "-i / --ip")
        sys.exit()

else:
    menu()
