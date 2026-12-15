"""NFS Undercover/ProStreet 'BIN' string hash (as in UCGT Hash.calcBin): h = idx(c0); h = idx(c) + 33*h + 33, idx = ord(c) - 33."""
def binhash(s):
    s = s.strip()
    h = ord(s[0]) - 33
    for ch in s[1:]:
        h = ((ord(ch) - 33) + 33 * h + 33) & 0xFFFFFFFF
    return h & 0xFFFFFFFF
