# this file contains the program's constants and some helper functions

import struct
import socket

MAGIC_COOKIE = 0xabcddcba

OFFER_TYPE = 0x2
REQUEST_TYPE = 0x3
PAYLOAD_TYPE = 0x4

OFFER_PORT = 13122

TEAM_NAME = "404 Team Not Found" # up to 32 bytes after encoding, otherwise will be truncated!

RESULT_NOT_OVER = 0x0
RESULT_TIE      = 0x1
RESULT_LOSS     = 0x2
RESULT_WIN      = 0x3

# ------------------------------- offer packet -----------------------------------------

def pack_offer(server_port: int) -> bytes:
    name_bytes = TEAM_NAME.encode("utf-8")[:32].ljust(32, b'\x00') #padding with zeros if needed
    return struct.pack("!IBH32s", #format
                       MAGIC_COOKIE,
                       OFFER_TYPE,
                       server_port,
                       name_bytes)

def unpack_offer(data: bytes):
    if len(data) < 39:
        return None
    cookie, msg_type, server_port, name = struct.unpack("!IBH32s", data[:39]) # it knows where each variable ends because of the format we defined in pack_offer. if name.length > 32 bytes, it truncates it.
    if cookie != MAGIC_COOKIE or msg_type != OFFER_TYPE:
        return None
    return server_port, name.rstrip(b'\x00').decode("utf-8", errors = "replace") # gets rid of the padding and decodes it back to text (utf-8 by default)

# ------------------------------- request packet -----------------------------------------

def pack_request(rounds: int) -> bytes:
    if not (1 <= rounds <= 255):
        raise ValueError("rounds must fit in 1 byte (1..255)")

    name_bytes = TEAM_NAME.encode("utf-8")[:32].ljust(32, b'\x00')
    return struct.pack("!IBB32s",
                       MAGIC_COOKIE,
                       REQUEST_TYPE,
                       rounds,
                       name_bytes)

def unpack_request(data: bytes):
    if len(data) < 38:
        return None
    cookie, msg_type, rounds, name = struct.unpack("!IBB32s", data[:38])
    if cookie != MAGIC_COOKIE or msg_type != REQUEST_TYPE:
        return None
    return rounds, name.rstrip(b'\x00').decode("utf-8", errors="replace")

# ------------------------------- payload packet -----------------------------------------

# server -> client: MAGIC_COOKIE(4) + packet type(1) + result(1) + card(rank(2), suit(1))
def pack_server_payload(result: int, rank: int, suit: int) -> bytes:
    if not (0 <= result <= 3):
        raise ValueError("result must be between 0 and 3")
    if not (1 <= rank <= 13):
        raise ValueError("rank must be beteween 1 and 13")
    if not (0 <= suit <= 3):
        raise ValueError("suit must be between 0 and 3")

    return struct.pack("!IBBHB",
                        MAGIC_COOKIE,
                        PAYLOAD_TYPE, 
                        result, 
                        rank, 
                        suit)

def unpack_server_payload(data: bytes):
    if len(data) < 9:
        return None
    cookie, msg_type, result, rank, suit = struct.unpack("!IBBHB", data[:9])
    if cookie != MAGIC_COOKIE or msg_type != PAYLOAD_TYPE:
        return None
    return result, rank, suit


# client -> server: MAGIC_COOKIE(4) + packet type(1) + player's decision(5)
def pack_client_payload(decision: str) -> bytes:
    if decision not in ("Hittt", "Stand"):
        raise ValueError("decision must be exactly 'Hittt' or 'Stand'")
    decision_bytes = decision.encode("ascii")
    return struct.pack("!IB5s", 
                       MAGIC_COOKIE, 
                       PAYLOAD_TYPE, 
                       decision_bytes)

def unpack_client_payload(data: bytes):
    if len(data) < 10:
        return None
    cookie, msg_type, decision_bytes = struct.unpack("!IB5s", data[:10])
    if cookie != MAGIC_COOKIE or msg_type != PAYLOAD_TYPE:
        return None
    try:
        decision = decision_bytes.decode("ascii")
    except UnicodeDecodeError:
        return None
    if decision not in ("Hittt", "Stand"):
        return None
    return decision

def recv_exact(sock: socket.socket, n: int) -> bytes: # to receive exactly n bytes in a TCP connection
    chunks = []
    received = 0
    while received < n:
        chunk = sock.recv(n - received)
        if not chunk:
            raise ConnectionError("Client/Server closed connection while receiving")
        chunks.append(chunk)
        received += len(chunk)
    return b"".join(chunks)

def card_points(rank: int) -> int: # how many points a card represents (suit is irrelevant)
    if 11 <= rank <= 13: # J/Q/K
        return 10
    return rank