import Foundation

// The handover of this iPhone to a task (item 2334). Only this phone's own key answers a question or sets the rule;
// the app asks Face ID before it sends Allow or a rule that hands the phone over unasked.

extension DaemonAPI {
    /// Who holds the phone, and the question that waits.
    public func phoneLease() async throws(DaemonRequestError) -> PhoneLease {
        try await get("/api/phone/lease", query: [])
    }

    /// The owner's answer to the question `askId`; 404 when it no longer waits.
    public func answerPhoneLease(_ askId: String, allow: Bool) async throws(DaemonRequestError) -> PhoneLease {
        try await send("POST", "/api/phone/lease/\(askId)", body: Self.json(PhoneLeaseAnswer(allow: allow)))
    }

    /// Take the phone back from the task that holds it; a question that waits is answered no.
    public func takePhoneBack() async throws(DaemonRequestError) -> PhoneLease {
        try await send("DELETE", "/api/phone/lease", body: nil)
    }

    /// How a task comes to hold the phone from now on.
    public func setPhoneTake(_ rule: PhoneTakeRule) async throws(DaemonRequestError) -> PhoneLease {
        try await send("PUT", "/api/phone/take", body: Self.json(PhoneTakeSetting(take: rule)))
    }
}
