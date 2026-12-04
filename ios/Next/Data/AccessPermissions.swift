import Contacts
import CoreLocation
import DotEngine
import EventKit
import Foundation
import UIKit
import os

/// What iOS lets Dot Next reach (items 2622 and 2623): read at any time without asking anything, told to the Mac
/// (`PUT /api/phone/access`) when the app comes to the front, when Access opens and after a question; and the question
/// itself, asked only when the owner taps Connect on Access. A refused permission is given back in iOS Settings alone.
@MainActor
enum AccessPermissions {
    /// The four things of the phone's own that Access lists, each with the question iOS asks for it.
    enum Thing: Sendable {
        case calendars, reminders, contacts, location
    }

    /// What iOS lets Dot Next do with each now.
    static func now() -> AccessReport {
        AccessReport(calendars: permission(.calendars), reminders: permission(.reminders), contacts: permission(.contacts), location: permission(.location))
    }

    static func permission(_ thing: Thing) -> PhonePermission {
        switch thing {
        case .calendars: events(EKEventStore.authorizationStatus(for: .event))
        case .reminders: events(EKEventStore.authorizationStatus(for: .reminder))
        case .contacts: contacts(CNContactStore.authorizationStatus(for: .contacts))
        case .location: location(CLLocationManager())
        }
    }

    /// iOS's question for `thing`, asked now; what it lets after the owner answered.
    static func ask(_ thing: Thing) async -> PhonePermission {
        let logger: Logger = Logger(subsystem: "dev.dotagent.phone.next", category: "access")
        do {
            switch thing {
            case .calendars: _ = try await EKEventStore().requestFullAccessToEvents()
            case .reminders: _ = try await EKEventStore().requestFullAccessToReminders()
            case .contacts: _ = try await CNContactStore().requestAccess(for: .contacts)
            case .location: await LocationQuestion().ask()
            }
        } catch {
            // iOS answers a no as `false`; an error is iOS failing to ask, which the row then shows as still to connect.
            logger.error("a permission question failed thing=\(String(describing: thing), privacy: .public) error=\(String(describing: error), privacy: .public)")
        }
        return permission(thing)
    }

    /// Opens Dot Next's page of iOS Settings, where a permission refused is given back.
    static func openSettings() {
        guard let url: URL = URL(string: UIApplication.openSettingsURLString) else { return }
        UIApplication.shared.open(url)
    }

    // A state iOS adds later is read as not allowed here: nothing is taken for given that iOS did not say.
    private static func events(_ status: EKAuthorizationStatus) -> PhonePermission {
        switch status {
        case .fullAccess: .allowed
        case .writeOnly: .writeOnly
        case .notDetermined: .notAsked
        case .denied: .denied
        case .restricted: .restricted
        @unknown default: .restricted
        }
    }

    private static func contacts(_ status: CNAuthorizationStatus) -> PhonePermission {
        switch status {
        case .authorized: .allowed
        case .limited: .limited
        case .notDetermined: .notAsked
        case .denied: .denied
        case .restricted: .restricted
        @unknown default: .restricted
        }
    }

    private static func location(_ manager: CLLocationManager) -> PhonePermission {
        switch manager.authorizationStatus {
        case .authorizedWhenInUse, .authorizedAlways: manager.accuracyAuthorization == .reducedAccuracy ? .approximate : .allowed
        case .notDetermined: .notAsked
        case .denied: .denied
        case .restricted: .restricted
        @unknown default: .restricted
        }
    }
}

/// iOS's "while using the app" question for the location, waited on until the owner answers it.
@MainActor
private final class LocationQuestion: NSObject, @preconcurrency CLLocationManagerDelegate {
    private let manager: CLLocationManager = CLLocationManager()
    private var answered: CheckedContinuation<Void, Never>?

    func ask() async {
        guard manager.authorizationStatus == .notDetermined else { return }
        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            answered = continuation
            manager.delegate = self
            manager.requestWhenInUseAuthorization()
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        // Called once at once with the state before the question, and again with the owner's answer.
        guard manager.authorizationStatus != .notDetermined, let answered else { return }
        self.answered = nil
        answered.resume()
    }
}
