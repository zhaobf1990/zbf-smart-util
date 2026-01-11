package org.example.renamepic;

import com.drew.imaging.ImageMetadataReader;
import com.drew.metadata.Metadata;
import com.drew.metadata.exif.ExifSubIFDDirectory;
import com.drew.metadata.exif.ExifIFD0Directory;
import com.drew.metadata.mov.metadata.QuickTimeMetadataDirectory;
import com.drew.metadata.mp4.media.Mp4MetaDirectory;
import com.drew.metadata.mp4.media.Mp4VideoDirectory;
import com.sun.org.slf4j.internal.Logger;
import com.sun.org.slf4j.internal.LoggerFactory;

import java.io.File;
import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.TimeZone;

/**
 * @author moyuan
 * @since 2026/1/10 19:34
 **/
public class PhotoMetadataUtils {
    // 创建日志记录器实例
    private static final Logger logger = LoggerFactory.getLogger(PhotoMetadataUtils.class);
    // EXIF 时间格式（注意是冒号分隔年月日）
    private static final String EXIF_DATETIME_PATTERN = "yyyy:MM:dd HH:mm:ss";
    private static final SimpleDateFormat EXIF_FORMATTER = new SimpleDateFormat(EXIF_DATETIME_PATTERN);

    static {
        // EXIF 时间通常为本地时间，不带时区。这里设为系统默认时区（可根据需求调整）
        EXIF_FORMATTER.setTimeZone(TimeZone.getDefault());
    }

    /**
     * 从图像文件中提取原始拍摄时间（优先使用 DateTimeOriginal）
     *
     * @param imageFile 图像文件（必须存在且可读）
     * @return 拍摄时间的 Date 对象，若无法获取则返回 null
     */
    public static Date extractCaptureTime(File imageFile) {
        if (imageFile == null || !imageFile.exists() || !imageFile.canRead()) {
            return null;
        }

        try {
            Metadata metadata = ImageMetadataReader.readMetadata(imageFile);

            // 1. 优先尝试 DateTimeOriginal（最可靠）
            ExifSubIFDDirectory subIfdDir = metadata.getFirstDirectoryOfType(ExifSubIFDDirectory.class);
            if (subIfdDir != null) {
                if (subIfdDir.containsTag(ExifSubIFDDirectory.TAG_DATETIME_ORIGINAL)) {
                    String dateTimeStr = subIfdDir.getString(ExifSubIFDDirectory.TAG_DATETIME_ORIGINAL);
                    return parseExifDateTime(dateTimeStr);
                }
            }
            ExifIFD0Directory exifIFD0Directory = metadata.getFirstDirectoryOfType(ExifIFD0Directory.class);
            if (exifIFD0Directory != null) {
                if (exifIFD0Directory.containsTag(ExifIFD0Directory.TAG_DATETIME)) {
                    String dateTimeStr = exifIFD0Directory.getString(ExifIFD0Directory.TAG_DATETIME);
                    return parseExifDateTime(dateTimeStr);
                }
            }
            QuickTimeMetadataDirectory quickTimeMetadataDirectory = metadata.getFirstDirectoryOfType(QuickTimeMetadataDirectory.class);
            if (quickTimeMetadataDirectory != null) {
                if (quickTimeMetadataDirectory.containsTag(QuickTimeMetadataDirectory.TAG_CREATION_DATE)) {
                    return quickTimeMetadataDirectory.getDate(QuickTimeMetadataDirectory.TAG_CREATION_DATE);
                }
            }
            Mp4VideoDirectory mp4VideoDirectory = metadata.getFirstDirectoryOfType(Mp4VideoDirectory.class);
            if (mp4VideoDirectory != null) {
                if (mp4VideoDirectory.containsTag(Mp4MetaDirectory.TAG_CREATION_TIME)) {
                    return mp4VideoDirectory.getDate(Mp4MetaDirectory.TAG_CREATION_TIME);
                }
            }

//            // 2. 其次尝试 CreateDate（部分相机使用）
//            if (subIfdDir != null && subIfdDir.containsTag(ExifSubIFDDirectory.TAG_CREATE_DATE)) {
//                String dateTimeStr = subIfdDir.getString(ExifSubIFDDirectory.TAG_CREATE_DATE);
//                return parseExifDateTime(dateTimeStr);
//            }
//
//            // 3. 最后尝试 DateTime（可能被修改过）
//            ExifIFD0Directory ifd0Dir = metadata.getFirstDirectoryOfType(ExifIFD0Directory.class);
//            if (ifd0Dir != null && ifd0Dir.containsTag(ExifIFD0Directory.TAG_DATETIME)) {
//                String dateTimeStr = ifd0Dir.getString(ExifIFD0Directory.TAG_DATETIME);
//                return parseExifDateTime(dateTimeStr);
//            }
            return null; // 未找到有效时间
        } catch (Exception e) {
            // 捕获所有异常（包括 ImageProcessingException、IOException、NPE 等），避免崩溃
            logger.error("提取拍摄时间失败 filePath={}", imageFile.getAbsolutePath(), e);
            System.err.println("提取拍摄时间失败: " + e.getMessage());
            return null; // 未找到有效时间
        }
    }

    /**
     * 安全解析 EXIF 时间字符串
     */
    private static Date parseExifDateTime(String dateTimeStr) {
        if (dateTimeStr == null || dateTimeStr.trim().isEmpty()) {
            return null;
        }
        try {
            // 有些设备会在末尾加时区（如 "+08:00"），先截断只保留前19位（"yyyy:MM:dd HH:mm:ss"）
            if (dateTimeStr.length() > 19) {
                dateTimeStr = dateTimeStr.substring(0, 19);
            }
            return EXIF_FORMATTER.parse(dateTimeStr);
        } catch (ParseException e) {
            System.err.println("EXIF 时间格式解析失败: " + dateTimeStr);
            return null;
        }
    }

    /**
     * 获取格式化后的拍摄时间字符串（例如：2025-08-15 14:30:22）
     *
     * @param imageFile 图像文件
     * @return 格式化时间字符串，若失败返回 null
     */
    public static String extractCaptureTimeAsString(File imageFile) {
        Date date = extractCaptureTime(imageFile);
        if (date == null) {
            return null;
        }
        SimpleDateFormat outputFormat = new SimpleDateFormat("yyyy-MM-dd HHmmss");
        outputFormat.setTimeZone(TimeZone.getDefault());
        return outputFormat.format(date);
    }


    public static void main(String[] args) {
        System.out.println(extractCaptureTimeAsString(new File("/Volumes/ZBF移动硬盘/我的照片/2015年照片/IMG_0379.JPG")));
    }
}
