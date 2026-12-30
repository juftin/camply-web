import CryptoKit
import Foundation

// RFC 8291 Appendix A receiver keys and ciphertext.
func decode(_ value: String) -> Data {
    let normalized = value.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
    return Data(base64Encoded: normalized + String(repeating: "=", count: (4 - normalized.count % 4) % 4))!
}

let keys = WebPushKeys.Keys(
    privateKey: try P256.KeyAgreement.PrivateKey(rawRepresentation: decode("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94")),
    auth: decode("BTBZMqHH6r4Tts7J_aSIgg")
)
let record = "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
let plaintext = try WebPushKeys.decrypt(record, keys: keys)
precondition(String(decoding: plaintext, as: UTF8.self) == "When I grow up, I want to be a watermelon")
var tampered = decode(record)
tampered[tampered.count - 1] ^= 1
do {
    _ = try WebPushKeys.decrypt(WebPushKeys.encode(tampered), keys: keys)
    fatalError("Tampered Web Push record was accepted")
} catch CryptoKitError.authenticationFailure {
    print("RFC 8291 test vector and tampered-record check passed")
}

precondition(PushAlert(title: "", body: "", url: "/notifications", subscriptionId: nil, registrationId: nil).route == "/notifications")
precondition(PushAlert(title: "", body: "", url: "/notifications?redirect=elsewhere", subscriptionId: nil, registrationId: nil).route == "/dashboard")
let scanRoute = "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834"
let openingRoute = "\(scanRoute)?campground_id=cg%207&campsite_id=site%2F42#results"
precondition(PushAlert(title: "", body: "", url: openingRoute, subscriptionId: nil, registrationId: nil).route == openingRoute)
precondition(PushAlert(title: "", body: "", url: "\(scanRoute)#results", subscriptionId: nil, registrationId: nil).route == "\(scanRoute)#results")
for invalid in ["//example.test", "\(scanRoute)?redirect=elsewhere", "\(scanRoute)?campsite_id=%GG#results"] {
    precondition(PushAlert(title: "", body: "", url: invalid, subscriptionId: nil, registrationId: nil).route == "/dashboard")
}
