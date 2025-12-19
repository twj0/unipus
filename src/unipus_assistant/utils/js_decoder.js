/**
 * JS解密器 - 基于RC4算法
 * 输入：JSON格式的 {blob, k, schema}
 * 输出：JSON格式的解密结果
 */

// 引入crypto-js库（需要先安装：npm install crypto-js）
const CryptoJS = require('crypto-js');

// 从stdin读取输入
let inputData = '';
process.stdin.on('data', (chunk) => {
    inputData += chunk;
});

process.stdin.on('end', () => {
    try {
        const input = JSON.parse(inputData);
        const result = decode(input.blob, input.k, input.schema);
        console.log(JSON.stringify(result));
    } catch (error) {
        console.log(JSON.stringify({
            success: false,
            error: error.message,
            stack: error.stack
        }));
    }
});

/**
 * 解密函数 - 基于RC4算法
 */
function decode(blob, k, schema) {
    try {
        // 移除 "unipus." 前缀
        if (!blob.startsWith('unipus.')) {
            return {
                success: false,
                error: 'Invalid blob format: missing unipus. prefix'
            };
        }

        const hexData = blob.substring(7);

        // 提取IV（前32字符）和加密数据
        const iv = hexData.substring(0, 32);
        const encryptedHex = hexData.substring(32);

        // 尝试不同的密钥组合
        const keyVariants = [
            k,                          // 只用k
            schema,                     // 只用schema
            k + schema,                 // k + schema
            schema + k,                 // schema + k
            `${k}_${schema}`,          // k_schema
            `${schema}_${k}`,          // schema_k
        ];

        for (const key of keyVariants) {
            try {
                // 方法1: RC4解密
                const decrypted1 = CryptoJS.RC4.decrypt(
                    CryptoJS.enc.Hex.parse(encryptedHex).toString(CryptoJS.enc.Base64),
                    key
                );
                const plaintext1 = decrypted1.toString(CryptoJS.enc.Utf8);

                if (plaintext1 && plaintext1.length > 0) {
                    return {
                        success: true,
                        data: plaintext1,
                        meta: {
                            method: 'RC4',
                            key: key,
                            iv: iv
                        }
                    };
                }
            } catch (e) {
                // 继续尝试下一个密钥
            }

            try {
                // 方法2: AES-CBC解密
                const decrypted2 = CryptoJS.AES.decrypt(
                    CryptoJS.enc.Hex.parse(encryptedHex).toString(CryptoJS.enc.Base64),
                    CryptoJS.enc.Utf8.parse(key),
                    {
                        iv: CryptoJS.enc.Hex.parse(iv),
                        mode: CryptoJS.mode.CBC,
                        padding: CryptoJS.pad.Pkcs7
                    }
                );
                const plaintext2 = decrypted2.toString(CryptoJS.enc.Utf8);

                if (plaintext2 && plaintext2.length > 0) {
                    return {
                        success: true,
                        data: plaintext2,
                        meta: {
                            method: 'AES-CBC',
                            key: key,
                            iv: iv
                        }
                    };
                }
            } catch (e) {
                // 继续尝试下一个密钥
            }
        }

        // 所有方法都失败
        return {
            success: false,
            error: 'All decryption methods failed',
            meta: {
                blob_length: blob.length,
                hex_length: hexData.length,
                iv: iv,
                encrypted_length: encryptedHex.length,
                tried_keys: keyVariants
            }
        };

    } catch (error) {
        return {
            success: false,
            error: error.message,
            stack: error.stack
        };
    }
}
