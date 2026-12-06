import struct
d = open("system.img","rb").read()
print(d[:16])                                  # b"TOKIFS\x00\x00" + ver + count
name = d[16:32]; print(name)                   # b"BOOT"...
off  = struct.unpack_from("<Q", d, 16+32)[0]
ln   = struct.unpack_from("<Q", d, 16+40)[0]
print(hex(off), hex(ln))
print(d[off:off+8])                            # expect b"TOKI64MI"
