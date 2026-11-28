package org.example.renamepic;

import com.drew.imaging.ImageMetadataReader;
import com.drew.metadata.Metadata;
import com.drew.metadata.exif.ExifSubIFDDirectory;
import com.drew.metadata.exif.ExifIFD0Directory;
import com.drew.metadata.mov.metadata.QuickTimeMetadataDirectory;
import com.drew.metadata.mp4.media.Mp4MetaDirectory;
import com.drew.metadata.mp4.media.Mp4VideoDirectory;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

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
    // 输出时间格式：年月日时分秒
    private static final String OUTPUT_DATETIME_PATTERN = "yyyy-MM-dd HHmmss";

    /**
     * 从图像文件中提取原始拍摄时间。
     * 依次尝试 DateTimeOriginal -> DateTime -> QuickTime 创建时间 -> MP4 创建时间，
     * 某个字段存在但解析失败时继续尝试下一个字段，而不是直接返回 null。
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
            if (subIfdDir != null && subIfdDir.containsTag(ExifSubIFDDirectory.TAG_DATETIME_ORIGINAL)) {
                String dateTimeStr = subIfdDir.getString(ExifSubIFDDirectory.TAG_DATETIME_ORIGINAL);
                Date date = parseExifDateTime(dateTimeStr);
                if (date != null) {
                    return date;
                }
                logger.warn("DateTimeOriginal 解析失败，继续尝试其它时间字段 filePath={} value={}",
                        imageFile.getAbsolutePath(), dateTimeStr);
            }

            // 2. 其次尝试 IFD0 的 DateTime
            ExifIFD0Directory exifIFD0Directory = metadata.getFirstDirectoryOfType(ExifIFD0Directory.class);
            if (exifIFD0Directory != null && exifIFD0Directory.containsTag(ExifIFD0Directory.TAG_DATETIME)) {
                String dateTimeStr = exifIFD0Directory.getString(ExifIFD0Directory.TAG_DATETIME);
                Date date = parseExifDateTime(dateTimeStr);
                if (date != null) {
                    return date;
                }
                logger.warn("DateTime 解析失败，继续尝试其它时间字段 filePath={} value={}",
                        imageFile.getAbsolutePath(), dateTimeStr);
            }

            // 3. 再尝试 QuickTime（mov）的创建时间
            QuickTimeMetadataDirectory quickTimeMetadataDirectory =
                    metadata.getFirstDirectoryOfType(QuickTimeMetadataDirectory.class);
            if (quickTimeMetadataDirectory != null
                    && quickTimeMetadataDirectory.containsTag(QuickTimeMetadataDirectory.TAG_CREATION_DATE)) {
                Date date = quickTimeMetadataDirectory.getDate(QuickTimeMetadataDirectory.TAG_CREATION_DATE);
                if (date != null) {
                    return date;
                }
            }

            // 4. 最后尝试 MP4 的创建时间
            Mp4VideoDirectory mp4VideoDirectory = metadata.getFirstDirectoryOfType(Mp4VideoDirectory.class);
            if (mp4VideoDirectory != null && mp4VideoDirectory.containsTag(Mp4MetaDirectory.TAG_CREATION_TIME)) {
                Date date = mp4VideoDirectory.getDate(Mp4MetaDirectory.TAG_CREATION_TIME);
                if (date != null) {
                    return date;
                }
            }

            return null; // 未找到有效时间
        } catch (Exception e) {
            // 捕获所有异常（包括 ImageProcessingException、IOException、NPE 等），避免崩溃
            logger.error("提取拍摄时间失败 filePath={} exception={}", imageFile.getAbsolutePath(), e.getMessage(), e);
            return null; // 未找到有效时间
        }
    }

    /**
     * 安全解析 EXIF 时间字符串
     *
     * @param dateTimeStr EXIF 中的时间字符串
     * @return 解析结果，失败返回 null
     */
    private static Date parseExifDateTime(String dateTimeStr) {
        if (dateTimeStr == null || dateTimeStr.trim().isEmpty()) {
            return null;
        }
        try {
            // 有些设备会在末尾加时区（如 "+08:00"），先截断只保留前19位（"yyyy:MM:dd HH:mm:ss"）
            String value = dateTimeStr.length() > 19 ? dateTimeStr.substring(0, 19) : dateTimeStr;
            // SimpleDateFormat 不是线程安全的，每次新建一个
            SimpleDateFormat formatter = new SimpleDateFormat(EXIF_DATETIME_PATTERN);
            // EXIF 时间通常为本地时间，不带时区
            formatter.setTimeZone(TimeZone.getDefault());
            return formatter.parse(value);
        } catch (ParseException e) {
            logger.warn("EXIF 时间格式解析失败 value={}", dateTimeStr);
            return null;
        }
    }

    /**
     * 获取格式化后的拍摄时间字符串（例如：2025-08-15 143022）
     *
     * @param imageFile 图像文件
     * @return 格式化时间字符串，若失败返回 null
     */
    public static String extractCaptureTimeAsString(File imageFile) {
        Date date = extractCaptureTime(imageFile);
        if (date == null) {
            return null;
        }
        SimpleDateFormat outputFormat = new SimpleDateFormat(OUTPUT_DATETIME_PATTERN);
        outputFormat.setTimeZone(TimeZone.getDefault());
        return outputFormat.format(date);
    }
}
