package org.example.renamepic;

import java.io.File;

/**
 * @author moyuan
 * @since 2026/1/10 20:18
 **/
public class FileUtils {
    /**
     * 获取文件扩展名（不带点）
     * @param file 文件对象
     * @return 扩展名字符串，若无扩展名返回空字符串
     */
    public static String getFileExtension(File file) {
        if (file == null || !file.isFile()) {
            return "";
        }
        String name = file.getName();
        int lastDotIndex = name.lastIndexOf('.');
        if (lastDotIndex == -1 || lastDotIndex == 0 || lastDotIndex == name.length() - 1) {
            return "";
        }
        return name.substring(lastDotIndex + 1).toLowerCase();
    }

    /**
     * 获取文件扩展名（带点）
     * @param file 文件对象
     * @return 扩展名字符串，若无扩展名返回空字符串
     */
    public static String getFileExtensionWithDot(File file) {
        String ext = getFileExtension(file);
        return ext.isEmpty() ? "" : "." + ext;
    }
}
