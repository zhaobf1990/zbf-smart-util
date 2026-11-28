package org.example.renamepic;

import javax.imageio.ImageIO;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;

/**
 * 生成带 EXIF DateTimeOriginal 的真实 JPEG，用于重命名逻辑的回归验证。
 * <p>
 * 图片像素颜色由调用方指定，方便事后通过像素值反查文件来源，验证「没有覆盖、没有丢文件」。
 */
public class TestJpegFactory {

    /**
     * 在指定目录下生成一张带 EXIF 拍摄时间的 JPEG
     *
     * @param dir          目标目录
     * @param name         文件名
     * @param exifDateTime EXIF DateTimeOriginal，形如 2025:08:15 14:30:22
     * @param rgb          图片像素颜色，用于标识文件来源
     * @return 生成的文件
     */
    public static File makeJpeg(File dir, String name, String exifDateTime, int rgb) throws Exception {
        BufferedImage img = new BufferedImage(8, 8, BufferedImage.TYPE_INT_RGB);
        for (int x = 0; x < 8; x++) {
            for (int y = 0; y < 8; y++) {
                img.setRGB(x, y, rgb);
            }
        }
        ByteArrayOutputStream raw = new ByteArrayOutputStream();
        ImageIO.write(img, "jpg", raw);
        byte[] jpeg = raw.toByteArray();

        byte[] app1 = buildApp1Segment(exifDateTime);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        out.write(jpeg, 0, 2);                       // SOI
        out.write(app1);                             // APP1（EXIF）
        out.write(jpeg, 2, jpeg.length - 2);         // 其余原图

        File file = new File(dir, name);
        try (FileOutputStream fos = new FileOutputStream(file)) {
            fos.write(out.toByteArray());
        }
        return file;
    }

    /**
     * 读取图片左上角像素的颜色，用于识别文件来源
     *
     * @param file 图片文件
     * @return 像素颜色
     */
    public static int readPixel(File file) throws Exception {
        BufferedImage img = ImageIO.read(file);
        return img.getRGB(0, 0);
    }

    /**
     * 构造 JPEG 的 APP1 段（内含 TIFF/EXIF）
     * 注意：JPEG 段长度是大端，TIFF 内部是小端。
     *
     * @param exifDateTime EXIF DateTimeOriginal
     * @return APP1 段的字节内容
     */
    private static byte[] buildApp1Segment(String exifDateTime) throws Exception {
        byte[] tiff = buildTiff(exifDateTime);
        int segmentLength = 2 + 6 + tiff.length;
        ByteArrayOutputStream seg = new ByteArrayOutputStream();
        seg.write(0xFF);
        seg.write(0xE1);
        seg.write((segmentLength >> 8) & 0xFF);       // 段长度，大端
        seg.write(segmentLength & 0xFF);
        seg.write("Exif".getBytes());
        seg.write(0);
        seg.write(0);
        seg.write(tiff);
        return seg.toByteArray();
    }

    /**
     * 构造 little-endian 的 TIFF 数据块，其中 ExifIFD 携带 DateTimeOriginal
     *
     * @param exifDateTime EXIF DateTimeOriginal
     * @return TIFF 数据块
     */
    private static byte[] buildTiff(String exifDateTime) {
        byte[] str = (exifDateTime + "\0").getBytes();
        int exifIfdOffset = 38;
        int strOffset = exifIfdOffset + 2 + 12 + 4;
        ByteArrayOutputStream o = new ByteArrayOutputStream();

        // TIFF 头：小端标识 + 魔数 42 + IFD0 偏移
        o.write('I');
        o.write('I');
        writeShort(o, 42);
        writeInt(o, 8);

        // IFD0：ExifIFDPointer + Orientation
        writeShort(o, 2);
        writeShort(o, 0x8769);
        writeShort(o, 4);
        writeInt(o, 1);
        writeInt(o, exifIfdOffset);
        writeShort(o, 0x0112);
        writeShort(o, 3);
        writeInt(o, 1);
        writeInt(o, 1);
        writeInt(o, 0);

        // ExifIFD：DateTimeOriginal
        writeShort(o, 1);
        writeShort(o, 0x9003);
        writeShort(o, 2);
        writeInt(o, str.length);
        writeInt(o, strOffset);
        writeInt(o, 0);

        // 字符串数据
        o.write(str, 0, str.length);
        return o.toByteArray();
    }

    private static void writeShort(ByteArrayOutputStream o, int v) {
        o.write(v & 0xFF);
        o.write((v >> 8) & 0xFF);
    }

    private static void writeInt(ByteArrayOutputStream o, int v) {
        writeShort(o, v & 0xFFFF);
        writeShort(o, (v >> 16) & 0xFFFF);
    }
}
