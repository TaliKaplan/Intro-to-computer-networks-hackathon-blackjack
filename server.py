import socket
import threading
import time
import random
from protocol import (pack_offer, unpack_request, pack_server_payload, unpack_client_payload, recv_exact, card_points,
                      OFFER_PORT, TEAM_NAME, RESULT_NOT_OVER, RESULT_WIN, RESULT_LOSS, RESULT_TIE)

MAX_CONCURRENT_CLIENTS = 10
client_sem = threading.Semaphore(MAX_CONCURRENT_CLIENTS)

def offer_broadcast(server_port):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: # create socket that uses IPv4 and UDP, the socket will be closed automatically in the end of this method.
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1) # enable broadcast
        
        msg = pack_offer(server_port)

        while True:
            s.sendto(msg, ('255.255.255.255', OFFER_PORT)) # 255.255.255.255 means broadcast
            print(f"[SERVER] Offer sent (team='{TEAM_NAME}', server's_port={server_port})")
            time.sleep(1) #sleeps for 1sec to avoid busy while waiting between offer UDP broadcasts

def handle_client(conn: socket.socket, addr):
    acquired = client_sem.acquire(blocking=False) # attempt to connect - there are only MAX_CONCURRENT_CLIENTS capacity at once
    if not acquired:
        print(f"[SERVER] Rejecting {addr}: too many clients")
        conn.close()
        return

    try:
        conn.settimeout(10)
        print(f"[SERVER] Client connected: {addr}")

        req_bytes = recv_exact(conn, 38)
        parsed = unpack_request(req_bytes)
        if not parsed:
            print(f"[SERVER] Bad request from {addr} (wrong cookie/type/format). Closing.")
            return

        # we got a valid request from a client, and there is space (CPU) to handle the client.
        rounds, client_name = parsed
        print(f"[SERVER] Request from '{client_name}' at {addr}: rounds={rounds}")

        for r in range(rounds): # each iteration is 1 round
            print(f"[SERVER] Starting round {r+1}/{rounds} with {client_name}")

            deck = make_deck() # new shuffled deck every round

            # Initial deal - 2 cards for each:
            player_cards = [deck.pop(), deck.pop()]
            dealer_cards = [deck.pop(), deck.pop()] # we will send only the first

            player_sum = hand_sum(player_cards)
            dealer_up = dealer_cards[0]

            # Send 3 payloads to client: player card1, player card2, dealer upcard
            for (rank, suit) in [player_cards[0], player_cards[1], dealer_up]:
                    conn.sendall(pack_server_payload(RESULT_NOT_OVER, rank, suit))

            # Player turn: receive Hit/Stand
            last_rank, last_suit = dealer_up
            while True:
                client_decision_bytes = recv_exact(conn, 10)
                client_decision = unpack_client_payload(client_decision_bytes)
                if not client_decision:
                    print(f"[SERVER] Bad payload action from {addr}. Closing.")
                    return

                if client_decision == "Stand":
                    # reveal dealer hidden card (dealer_cards[1])
                    hidden_rank, hidden_suit = dealer_cards[1]
                    last_rank, last_suit = hidden_rank, hidden_suit
                    conn.sendall(pack_server_payload(RESULT_NOT_OVER, hidden_rank, hidden_suit))

                    dealer_sum = hand_sum(dealer_cards)

                    # dealer hits until 17 or more
                    while dealer_sum < 17:
                        new_card = deck.pop()
                        dealer_cards.append(new_card)
                        dealer_sum += card_points(new_card[0])

                        last_rank, last_suit = new_card
                        conn.sendall(pack_server_payload(RESULT_NOT_OVER, last_rank, last_suit))

                    # decide result
                    if dealer_sum > 21:
                        conn.sendall(pack_server_payload(RESULT_WIN, last_rank, last_suit))
                    else:
                        if player_sum > dealer_sum:
                            conn.sendall(pack_server_payload(RESULT_WIN, last_rank, last_suit))
                        elif player_sum < dealer_sum:
                            conn.sendall(pack_server_payload(RESULT_LOSS, last_rank, last_suit))
                        else:
                            conn.sendall(pack_server_payload(RESULT_TIE, last_rank, last_suit))
                    break

                # player's decision == "Hittt"
                new_card = deck.pop()
                last_rank, last_suit = new_card
                player_cards.append(new_card)
                player_sum += card_points(new_card[0])

                # Send the new card (round not over yet, unless bust)
                if player_sum > 21:
                    conn.sendall(pack_server_payload(RESULT_LOSS, last_rank, last_suit))
                    break
                else:
                    conn.sendall(pack_server_payload(RESULT_NOT_OVER, last_rank, last_suit))

        # After rounds: close connection (client will compute win rate later when we add real results)
        print(f"[SERVER] Finished {rounds} rounds for {client_name}")

    except (ConnectionError, OSError, socket.timeout) as e:
        print(f"[SERVER] Connection error with {addr}: {e}")
    finally:
        try:
            conn.close()
        except Exception:
            pass
        client_sem.release()
        print(f"[SERVER] Client {addr} disconnected")

# -------------------------- helper functions for the server ------------------------------

def make_deck():
    deck = [(rank, suit) for rank in range(1, 14) for suit in range(4)]
    random.shuffle(deck)
    return deck

def hand_sum(cards):
    return sum(card_points(rank) for rank, _ in cards)

# -----------------------------------------------------------------------------------------

def main():
    tcp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    tcp_sock.bind(('', 0)) # dynamic port (whatever is available)
    tcp_sock.listen(10) # starts listening, but isn't blocked from running! can have until 10 attempts of connection in its waiting list.
    tcp_port = tcp_sock.getsockname()[1]

    print(f"[SERVER] TCP listening on port {tcp_port}")

    threading.Thread(target=offer_broadcast, # creates new thread to perform offer_broadcast (infinite loop) and starts running
                     args=(tcp_port,),
                     daemon=True).start()

    while True:
        try:
            conn, addr = tcp_sock.accept() # main thread: waits for a client to connect. the method accept is a blocking method!
        except OSError as e:
            print(f"[SERVER] accept() error: {e}")
            continue
        threading.Thread(target=handle_client, #after a client connected, creates a new thread to handle the client.
                        args=(conn, addr),
                        daemon=True).start()
        


if __name__ == "__main__":
    main()