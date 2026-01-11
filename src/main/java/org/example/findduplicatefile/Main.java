package org.example.findduplicatefile;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.File;
import java.io.InputStream;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.*;

/** 找出重复的文件， 未完工。
 * @author moyuan
 * @since 2026/1/11
 */
public class Main {
    private static final Logger log = LoggerFactory.getLogger(org.example.renamepic.Main.class);
    /**
     * 需要计算文件哈希的文件目录
     */
    private final static String PIC_DIRECTORY = "/Volumes/ZBF移动硬盘/我的照片/2015年照片";

    private static final Map<String, List<File>> hashToFile = new HashMap<>();

    public static void main(String[] args) {
        findDuplicateImage(new File(PIC_DIRECTORY));
        // 打印重复项
        for (List<File> files : hashToFile.values()) {
            if (files.size() > 1) {
                System.out.println("重复图片组：");
                files.forEach(f -> System.out.println("  " + f.getAbsolutePath()));
            }
        }
    }

//    public static void main(String[] args) throws Exception {
//
//        File file1 = new File("/Volumes/ZBF移动硬盘/我的照片/2014年照片/._2014-05-11 113714.jpg");
//        File file2 = new File("/Volumes/ZBF移动硬盘/我的照片/2014年照片/._2014-05-11 113407.jpg");
//        File file3 = new File("/Volumes/ZBF移动硬盘/我的照片/2014年照片/._2014-05-11 113355.jpg");
//        System.out.println(getFileHash(file1));
//        System.out.println(getFileHash(file2));
//        System.out.println(getFileHash(file3));
//    }

    /**
     * 读取文件的创建时间，重命文件，新的文件名带日期。
     * 有些文件名已经是带日期了，就不需要重命名
     * 有些照片的文件名是中文的，说明是特意修改的，重命名时在原名前增加日期保留原名。
     *
     * @param file 需要重命名的文件目录
     */
    private static void findDuplicateImage(File file) {
        if (file.isDirectory()) {
            if (file.listFiles() == null || file.listFiles().length == 0) {
                log.info("文件夹为空 {}", file.getAbsoluteFile());
                return;
            }
            Arrays.stream(file.listFiles()).forEach(childFile -> {
                if (childFile.isFile() && isImageFile(childFile)) {
                    String hash = null;
                    try {
                        hash = getFileHash(childFile);
                    } catch (Exception e) {
                        throw new RuntimeException(e);
                    }

                    hashToFile.computeIfAbsent(hash, k -> new ArrayList<>()).add(childFile);
                } else if (childFile.isDirectory()) {
                    findDuplicateImage(childFile);
                }
            });
        }
    }


    public static String getFileHash(File file) throws Exception {
        MessageDigest md = MessageDigest.getInstance("MD5");
        try (InputStream is = Files.newInputStream(file.toPath())) {
            byte[] buffer = new byte[8192];
            int bytesRead;
            while ((bytesRead = is.read(buffer)) != -1) {
                md.update(buffer, 0, bytesRead);
            }
        }
        return bytesToHex(md.digest());
    }

    private static String bytesToHex(byte[] bytes) {
        StringBuilder sb = new StringBuilder();
        for (byte b : bytes) {
            sb.append(String.format("%02x", b));
        }
        return sb.toString();
    }

    private static boolean isImageFile(File file) {
        if (file.getName().startsWith(".")) {
            return false;
        }
        String name = file.getName().toLowerCase();
        return name.endsWith(".jpg") || name.endsWith(".jpeg") || name.endsWith(".png") || name.endsWith(".gif") || name.endsWith(".bmp") || name.endsWith(".webp");
    }
}
