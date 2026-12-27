import CryptoKit
import Foundation
import Security

enum WebPushKeys {
    struct Keys {
        let privateKey: P256.KeyAgreement.PrivateKey
        let auth: Data
    }

    enum Failure: Error {
        case keychain(OSStatus)
        case invalidRecord
    }

    private static var query: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "com.camply.mobile.web-push",
            kSecAttrAccount as String: "receiver",
            kSecAttrAccessGroup as String: Bundle.main.object(forInfoDictionaryKey: "WebPushKeychainGroup") as? String ?? ""
        ]
    }

    static func load(create: Bool = false) throws -> Keys? {
        var lookup = query
        lookup[kSecReturnData as String] = true
        lookup[kSecMatchLimit as String] = kSecMatchLimitOne
        var found: CFTypeRef?
        let status = SecItemCopyMatching(lookup as CFDictionary, &found)
        if status == errSecSuccess {
            guard let data = found as? Data, data.count == 48 else { throw Failure.invalidRecord }
            return Keys(
                privateKey: try P256.KeyAgreement.PrivateKey(rawRepresentation: data.prefix(32)),
                auth: Data(data.suffix(16))
            )
        }
        guard status == errSecItemNotFound else { throw Failure.keychain(status) }
        guard create else { return nil }
        var random = [UInt8](repeating: 0, count: 16)
        let randomStatus = SecRandomCopyBytes(kSecRandomDefault, random.count, &random)
        guard randomStatus == errSecSuccess else { throw Failure.keychain(randomStatus) }
        let key = P256.KeyAgreement.PrivateKey()
        let auth = Data(random)
        var item = query
        item[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        item[kSecValueData as String] = key.rawRepresentation + auth
        let added = SecItemAdd(item as CFDictionary, nil)
        if added == errSecDuplicateItem { return try load() }
        guard added == errSecSuccess else { throw Failure.keychain(added) }
        return Keys(privateKey: key, auth: auth)
    }

    static func clear() throws {
        let status = SecItemDelete(query as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else {
            throw Failure.keychain(status)
        }
    }

    static func encode(_ data: Data) -> String {
        data.base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }

    static func decrypt(_ payload: String, keys: Keys) throws -> Data {
        guard payload.utf8.count <= 3867 else { throw Failure.invalidRecord }
        let base64 = payload.replacingOccurrences(of: "-", with: "+")
            .replacingOccurrences(of: "_", with: "/")
        guard let record = Data(base64Encoded: base64 + String(repeating: "=", count: (4 - base64.count % 4) % 4)),
              (103...2900).contains(record.count), record[20] == 65, record[21] == 4
        else { throw Failure.invalidRecord }

        let recordSize = record[16..<20].reduce(UInt32(0)) { ($0 << 8) | UInt32($1) }
        guard record.count - 86 < Int(recordSize) else { throw Failure.invalidRecord }
        let salt = record.prefix(16)
        let sender = Data(record[21..<86])
        let publicKey = try P256.KeyAgreement.PublicKey(x963Representation: sender)
        let shared = try keys.privateKey.sharedSecretFromKeyAgreement(with: publicKey)
        let info = Data("WebPush: info\0".utf8) + keys.privateKey.publicKey.x963Representation + sender
        let ikm = shared.hkdfDerivedSymmetricKey(using: SHA256.self, salt: keys.auth, sharedInfo: info, outputByteCount: 32)
        let key = HKDF<SHA256>.deriveKey(inputKeyMaterial: ikm, salt: salt,
            info: Data("Content-Encoding: aes128gcm\0".utf8), outputByteCount: 16)
        let nonceKey = HKDF<SHA256>.deriveKey(inputKeyMaterial: ikm, salt: salt,
            info: Data("Content-Encoding: nonce\0".utf8), outputByteCount: 12)
        let nonce = try nonceKey.withUnsafeBytes { try AES.GCM.Nonce(data: Data($0)) }
        let sealed = try AES.GCM.SealedBox(nonce: nonce, ciphertext: record[86..<(record.count - 16)], tag: record.suffix(16))
        let plaintext = try AES.GCM.open(sealed, using: key)
        guard let delimiter = plaintext.lastIndex(where: { $0 != 0 }), plaintext[delimiter] == 2 else {
            throw Failure.invalidRecord
        }
        return plaintext.prefix(upTo: delimiter)
    }

    static func notification(from userInfo: [AnyHashable: Any]) throws -> PushAlert? {
        guard let payload = userInfo["p"] as? String, let keys = try load() else { return nil }
        return try JSONDecoder().decode(PushAlert.self, from: decrypt(payload, keys: keys))
    }

    private static var retiredQuery: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "com.camply.mobile.web-push",
            kSecAttrAccount as String: "hosted-push-retired",
            kSecAttrAccessGroup as String: Bundle.main.object(forInfoDictionaryKey: "WebPushKeychainGroup") as? String ?? ""
        ]
    }

    static func saveRetiredRegistrations(_ ids: Set<String>) {
        guard let data = try? JSONEncoder().encode(Array(ids).sorted()) else { return }
        var deleteQuery = retiredQuery
        deleteQuery.removeValue(forKey: kSecReturnData as String)
        SecItemDelete(deleteQuery as CFDictionary)
        guard !ids.isEmpty else { return }
        var item = retiredQuery
        item[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        item[kSecValueData as String] = data
        SecItemAdd(item as CFDictionary, nil)
    }

    static func isRegistrationRetired(_ registrationId: String?) -> Bool {
        guard let registrationId, !registrationId.isEmpty else { return false }
        var lookup = retiredQuery
        lookup[kSecReturnData as String] = true
        lookup[kSecMatchLimit as String] = kSecMatchLimitOne
        var found: CFTypeRef?
        guard SecItemCopyMatching(lookup as CFDictionary, &found) == errSecSuccess,
              let data = found as? Data,
              let ids = try? JSONDecoder().decode([String].self, from: data)
        else { return false }
        return ids.contains(registrationId)
    }
}

struct PushAlert: Decodable {
    let title: String
    let body: String
    let url: String?
    let subscriptionId: String?
    let registrationId: String?

    enum CodingKeys: String, CodingKey {
        case title, body, url
        case subscriptionId = "subscription_id"
        case registrationId = "registration_id"
    }

    var route: String {
        guard let url, url.range(of: #"\A/dashboard(?:/scans/[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}(?:\?(?:campground_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+(?:&campsite_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+)?|campsite_id=(?:[A-Za-z0-9._~-]|%[A-Fa-f0-9]{2})+))?(?:#results)?)?\z"#,
                                 options: .regularExpression) != nil else { return "/dashboard" }
        return url
    }
}
