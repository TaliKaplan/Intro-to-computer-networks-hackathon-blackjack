import socket
import time
from protocol import (unpack_offer, pack_request, unpack_server_payload, pack_client_payload, recv_exact, card_points,
                      OFFER_PORT, TEAM_NAME, RESULT_NOT_OVER, RESULT_WIN, RESULT_LOSS, RESULT_TIE)

def main():
    while True: # get a valid input: number of rounds
        try:
            rounds = int(input("How many rounds? (1-255): ").strip())
            if 1 <= rounds <= 255:
                break
            print("Please enter a number between 1 and 255")
        except ValueError:
            print("Please enter a valid integer.")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1) # allows more than one client on the same computer to use the same port
        except Exception:
            pass  # in case the system doesn't support SO_REUSEPORT. In this case, just ignore it.

        s.bind(('', OFFER_PORT)) # determines: client's port in socket s = OFFER_PORT
        print("[CLIENT] Listening for offers...")

        while True:
            data, addr = s.recvfrom(1024) #len(offer) = 39 << 1024
            result = unpack_offer(data)
            if not result:
                continue

            server_port, server_name = result
            server_ip = addr[0]
            print(f"[CLIENT] Offer from '{server_name}' at {server_ip}:{server_port}")

            # TCP connection attempt
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp:
                    tcp.connect((server_ip, server_port))
                    tcp.settimeout(10)
                    req = pack_request(rounds)
                    tcp.sendall(req)
                    print(f"[CLIENT] Sent request: team='{TEAM_NAME}', rounds={rounds}")
                
                    wins = 0

                    for r in range(rounds):
                        print(f"\n[CLIENT] --- Round {r+1}/{rounds} ---")

                        initial = []

                        for _ in range(3): # receive initial cards: 2 client's and 1 server's
                            payload = recv_exact(tcp, 9)
                            res = unpack_server_payload(payload)
                            if not res:
                                raise ConnectionError("Bad server payload")
                            result, rank, suit = res
                            initial.append((result, rank, suit))

                        client_card1 = initial[0][1:]
                        client_card2 = initial[1][1:]
                        dealer_card1 = initial[2][1:]

                        print(f"[CLIENT] Your cards: {client_card1}, {client_card2}")
                        print(f"[CLIENT] Dealer upcard: {dealer_card1}")

                        player_sum = card_points(client_card1[0]) + card_points(client_card2[0])
                        dealer_sum = dealer_card1[0]

                        # the player chooses repeatedly Hit/Stand
                        while True:
                            choice = input("Hit or Stand? ").strip().lower()
                            if choice == "hit":
                                action = "Hittt"
                            elif choice == "stand":
                                action = "Stand"
                            else:
                                print("Type 'hit' or 'stand'")
                                continue
                            
                            #the client made his choice (hit/stand)
                            tcp.sendall(pack_client_payload(action))

                            if action == "Hittt":
                                payload = recv_exact(tcp, 9)
                                res = unpack_server_payload(payload)
                                if not res:
                                    raise ConnectionError("Bad server payload")
                                
                                result, rank, suit = res

                                player_sum += card_points(rank)
                                print(f"[CLIENT] Received card: (rank={rank}, suit={suit}), current sum={player_sum}, result={result}")

                                if result != RESULT_NOT_OVER:
                                    if result == RESULT_LOSS:
                                        print("[CLIENT] Round ended: LOSS (bust)")
                                    else: 
                                        raise ConnectionError("Bad server payload (result after a hit should be loss or game not over yet!)")
                                    break
                            
                            else: # action = "Stand"
                                while True:
                                    payload = recv_exact(tcp, 9)
                                    res = unpack_server_payload(payload)
                                    if not res:
                                        raise ConnectionError("Bad server payload (dealer turn)")
                                    
                                    result, rank, suit = res

                                    if result == RESULT_NOT_OVER:
                                        dealer_sum += rank
                                        print(f"[CLIENT] Dealer action: (rank={rank}, suit={suit}), current sum={dealer_sum}")
                                        continue

                                    # final result
                                    if result == RESULT_LOSS:
                                        print("[CLIENT] Round ended: LOSS")
                                    elif result == RESULT_TIE:
                                        print("[CLIENT] Round ended: TIE")
                                    elif result == RESULT_WIN:
                                        print("[CLIENT] Round ended: WIN")
                                        wins += 1
                                    break
                                break  # end of round
                    
                    win_rate = (float (wins) / rounds) * 100
                    print(f"Finished playing {rounds} rounds, win rate: {win_rate:.1f}%")

                time.sleep(5) # wait 5 seconds before starts listening to offers again

            except (OSError, ConnectionError, socket.timeout) as e:
                print(f"[CLIENT] Connection/game error: {e}. Returning to listen...")
                continue


if __name__ == "__main__":
    main()