import socket
import concurrent.futures

def check_port(ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        s.connect((ip, 80))
        s.close()
        return ip
    except:
        return None

ips = [f'192.168.18.{i}' for i in range(1, 255)]
found = []
with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
    results = executor.map(check_port, ips)
    found = [ip for ip in results if ip]
    
print('Found IPs with port 80 open:', found)
