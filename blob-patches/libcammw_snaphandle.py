#
# SPDX-License-Identifier: Apache-2.0
#
# Teach the stock Kalama camera middleware (libcammw / libcammw_util) the
# SnapAlloc buffer handle layout (vendor.gralloc.enable_snapalloc=1).
#
# cammw_util_shmem_make_image_buf_from_handle() (internal helper) and the
# importBuffer callback of cammw_util_shmem_attach_image_buf() access the
# gralloc handle directly with the legacy private_handle_t offsets. The
# SnapHandleData layout (hardware/qcom-caf/sm8550/display-core/snapalloc)
# moves these fields:
#
#   field                 legacy  snap
#   width (aligned px)    0x1c    0x24  (aligned_width_in_pixels)
#   height (aligned)      0x20    0x28
#   unaligned_width       0x24    0x2c
#   unaligned_height      0x28    0x30
#   format                0x2c    0x34
#   buffer_type           0x30    0x38
#   usage (u64)           0x40    0x48
#   size                  0x48    0x50
#   offset                0x4c    -     (no SnapHandle field; reads give 0,
#                                        the attach store is dropped)
#   base (u64)            0x54    0x58
#   fd                    0x0c    0x0c  (unchanged)
#
# SnapHandles keep UBWC as flag bit 27 (flags at 0x1c) on top of the base
# format, while libcammw expects the legacy UBWC codes. The three format reads
# that feed libcammw's format tables branch to small stubs placed in the zero
# padding after the executable segment, which rebuild
# NV12 UBWC (0x109 + UBWC -> 0x7fa30c06) and P010 UBWC (0x36 + UBWC -> 0x124).
#
# Sites are listed as virtual address (== file offset in the R E segment),
# original instruction word, patched instruction word.

import struct

_SNAP_FORMAT_STUB = {
    # ldr wD,[xB,#0x34]; ldr w16,[xB,#0x1c]; tbz w16,#27,ret; cmp wD,#0x109;
    # b.ne 1f; mov wD,#0x0c06; movk wD,#0x7fa3,lsl#16; ret;
    # 1: cmp wD,#0x36; b.ne ret; mov wD,#0x124; ret
    'w0_x20': [0xB9403680, 0xB9401E90, 0x36D80130, 0x7104241F, 0x54000081,
               0x528180C0, 0x72AFF460, 0xD65F03C0, 0x7100D81F, 0x54000041,
               0x52802480, 0xD65F03C0],
    'w0_x22': [0xB94036C0, 0xB9401ED0, 0x36D80130, 0x7104241F, 0x54000081,
               0x528180C0, 0x72AFF460, 0xD65F03C0, 0x7100D81F, 0x54000041,
               0x52802480, 0xD65F03C0],
    'w10_x22': [0xB94036CA, 0xB9401ED0, 0x36D80130, 0x7104255F, 0x54000081,
                0x528180CA, 0x72AFF46A, 0xD65F03C0, 0x7100D95F, 0x54000041,
                0x5280248A, 0xD65F03C0],
}


def _variant(base_make, base_attach, fmt_sites, stub_base):
    # fmt_sites: (make_image_buf_from_handle format, map format, plane format)
    m, a = base_make, base_attach
    sites = [
        # cammw_util_shmem_make_image_buf_from_handle helper
        (m + 0x0fc, 0xB9402EC8, 0xB94036C8),  # ldr w8,[x22,#0x2c] format
        (m + 0x254, 0xF84542C8, 0xF84582C8),  # ldur x8,[x22,#0x54] base
        (m + 0x264, 0xB9404AC8, 0xB94052C8),  # ldr w8,[x22,#0x48] size
        (m + 0x2b0, 0xB9404ECA, 0x2A1F03EA),  # ldr w10,[x22,#0x4c] offset -> mov w10,wzr
        (m + 0x2c0, 0xB9401EC9, 0xB94026C9),  # ldr w9,[x22,#0x1c] width
        (m + 0x2cc, 0xB94022C8, 0xB9402AC8),  # ldr w8,[x22,#0x20] height
        (m + 0x2d8, 0xF94022CB, 0xF94026CB),  # ldr x11,[x22,#0x40] usage
        # cammw_util_shmem_attach_image_buf importBuffer callback
        (a + 0x06c, 0xB9001D28, 0xB9002528),  # str width
        (a + 0x080, 0xB9002128, 0xB9002928),  # str height
        (a + 0x094, 0xB9002528, 0xB9002D28),  # str unaligned_width
        (a + 0x0a8, 0xB9002928, 0xB9003128),  # str unaligned_height
        (a + 0x0bc, 0xB9002D28, 0xB9003528),  # str format
        (a + 0x0d4, 0xB9003128, 0xB9003928),  # str buffer_type
        (a + 0x0ec, 0xB9004D28, 0xD503201F),  # str offset -> nop
    ]
    stubs = []
    for i, ((addr, orig), kind) in enumerate(
            zip(fmt_sites, ('w0_x20', 'w0_x22', 'w10_x22'))):
        stub = stub_base + i * 0x30
        bl = 0x94000000 | (((stub - addr) >> 2) & 0x3FFFFFF)
        sites.append((addr, orig, bl))
        stubs.append((stub, _SNAP_FORMAT_STUB[kind]))
    return sites, stubs, stub_base + len(stubs) * 0x30


_VARIANTS = [
    # libcammw.so (pdx234)
    _variant(0xD18E4, 0xD29C4,
             [(0xCFFC4, 0xB9402E80), (0xD1B6C, 0xB9402EC0), (0xD1BE0, 0xB9402ECA)],
             0x1C04C0),
    # libcammw.so (pdx237)
    _variant(0xD08E4, 0xD19C4,
             [(0xCEFC4, 0xB9402E80), (0xD0B6C, 0xB9402EC0), (0xD0BE0, 0xB9402ECA)],
             0x1BF4E0),
    # libcammw_util.so
    _variant(0x93D0, 0xA4C0,
             [(0x7AB0, 0xB9402E80), (0x9658, 0xB9402EC0), (0x96CC, 0xB9402ECA)],
             0xAEB0),
]


def _exec_phdr(data):
    assert data[:4] == b'\x7fELF' and data[4] == 2 and data[5] == 1
    phoff, = struct.unpack_from('<Q', data, 0x20)
    phentsize, phnum = struct.unpack_from('<HH', data, 0x36)
    for i in range(phnum):
        off = phoff + i * phentsize
        p_type, p_flags, p_offset, p_vaddr = struct.unpack_from('<IIQQ', data, off)
        if p_type == 1 and p_flags & 1:
            return off, p_offset, p_vaddr
    raise ValueError('no executable PT_LOAD')


def _word(data, off):
    return struct.unpack_from('<I', data, off)[0]


def patch(data):
    phdr, seg_off, seg_vaddr = _exec_phdr(data)
    assert seg_off == seg_vaddr
    filesz, = struct.unpack_from('<Q', data, phdr + 0x20)
    seg_end = seg_off + filesz
    for sites, stubs, stub_end in _VARIANTS:
        if not seg_end <= stubs[0][0] < seg_end + 0x10:
            continue
        if not all(_word(data, a) == o for a, o, _ in sites):
            continue
        out = bytearray(data)
        for stub, words in stubs:
            assert out[stub:stub + 4 * len(words)] == bytes(4 * len(words))
            struct.pack_into('<%dI' % len(words), out, stub, *words)
        for a, _, n in sites:
            struct.pack_into('<I', out, a, n)
        new_size = stub_end - seg_off
        struct.pack_into('<QQ', out, phdr + 0x20, new_size, new_size)
        return bytes(out)
    raise ValueError('unknown libcammw build or already patched')


def blob_fixup(ctx, file, file_path, *args, **kwargs):
    with open(file_path, 'rb') as f:
        data = f.read()
    data = patch(data)
    with open(file_path, 'wb') as f:
        f.write(data)
