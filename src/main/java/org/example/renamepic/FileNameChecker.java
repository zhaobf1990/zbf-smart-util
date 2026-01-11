package org.example.renamepic;

import java.nio.charset.StandardCharsets;

/**
 * @author moyuan
 * @since 2026/1/10 20:51
 **/
public class FileNameChecker {
    /**
     * 判断文件名是否包含中文字符
     * @param fileName 文件名字符串
     * @return true：包含中文，false：不包含中文
     */
    public static boolean containsChinese(String fileName) {
        if (fileName == null || fileName.isEmpty()) {
            return false;
        }
        byte[] bytes = fileName.getBytes(StandardCharsets.UTF_8);
        for (byte b : bytes) {
            // 中文字符在UTF-8编码中范围为0xE0-0xEF
            if (b >= (byte) 0xE0 && b <= (byte) 0xEF) {
                return true;
            }
        }
        return false;
    }
}
