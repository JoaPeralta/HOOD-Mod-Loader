"""Generate a masked dark paint material from a pair of locally installed BC1 textures."""
import base64
import struct




def _pixels(block):
    a, b, indices = struct.unpack("<HHI", block)
    def rgb565(x):
        return ((x >> 11) * 255 // 31, ((x >> 5) & 63) * 255 // 63, (x & 31) * 255 // 31)
    p, q = rgb565(a), rgb565(b)
    colors = [p + (255,), q + (255,)]
    if a > b:
        colors += [tuple((2*x + y)//3 for x,y in zip(p,q)) + (255,),
                   tuple((x + 2*y)//3 for x,y in zip(p,q)) + (255,)]
    else:
        colors += [tuple((x+y)//2 for x,y in zip(p,q)) + (255,), (0,0,0,0)]
    return [colors[(indices >> (2*i)) & 3] for i in range(16)]


def bake(read, first, second):
    def texture(name):
        data = read(name)
        if data[:4] != b"GST2" or len(data) != 10988 or struct.unpack_from("<HHII", data, 40) != (128,128,7,17):
            raise ValueError("Unexpected USPS BC1 texture layout")
        return data
    grey, purple = texture(first), texture(second)
    # Only recolor pixels that change between two factory liveries. Grilles, lamps,
    # wheels and UV-shared interior details retain their original colors.
    pos, pixels = 52, bytearray()
    for level in range(8):
        width = max(1,128 >> level)
        img = bytearray(4*width*width)
        for y in range(0,width,4):
            for x in range(0,width,4):
                g = _pixels(grey[pos:pos+8]); p = _pixels(purple[pos:pos+8]); pos += 8
                for k,(a,b) in enumerate(zip(g,p)):
                    xx, yy = x+k%4,y+k//4
                    if xx >= width or yy >= width: continue
                    diff = max(abs(a[c]-b[c]) for c in range(3))
                    lum = (a[0]*3 + a[1]*6 + a[2])//10
                    black = min(255,6+lum//4)
                    mix = min(32, max(0,diff-7))
                    color = bytes([(v*(32-mix)+black*mix)//32 for v in a[:3]]+[a[3]])
                    off = 4*(yy*width+xx)
                    img[off:off+4] = color
        pixels.extend(img)
    assert pos == len(grey)
    data = base64.b64encode(pixels).decode("ascii")
    return ('[gd_resource type="ImageTexture" load_steps=2 format=3]\n'
            '[sub_resource type="Image" id="Finish"]\n'
            'data = {"data": PackedByteArray("' + data + '"), "format": "RGBA8", "height": 128, "width": 128, "mipmaps": true}\n'
            '[resource]\nimage = SubResource("Finish")\n').encode()
