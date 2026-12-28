// Local macOS notification helper. Built in data/ on this machine only.
#import <Cocoa/Cocoa.h>

@interface JWDelegate : NSObject <NSApplicationDelegate, NSUserNotificationCenterDelegate>
@end
@implementation JWDelegate
- (BOOL)userNotificationCenter:(NSUserNotificationCenter *)center
    shouldPresentNotification:(NSUserNotification *)notification { return YES; }
- (void)openPage:(NSUserNotification *)note {
    NSURL *dir = NSBundle.mainBundle.bundleURL.URLByDeletingLastPathComponent;
    NSString *day = note.userInfo[@"day"];
    NSURL *page = [dir URLByAppendingPathComponent:@"progress.html"];
    if ([day isKindOfClass:NSString.class] && day.length == 10 &&
        [day rangeOfString:@"^[0-9]{4}-[0-9]{2}-[0-9]{2}$" options:NSRegularExpressionSearch].location == 0) {
        NSString *path = [NSString stringWithFormat:@"articles/%@/index.html", day];
        NSURL *target = [dir.URLByDeletingLastPathComponent URLByAppendingPathComponent:path];
        if ([NSFileManager.defaultManager fileExistsAtPath:target.path]) page = target;
    }
    [NSWorkspace.sharedWorkspace openURL:page];
}
- (void)userNotificationCenter:(NSUserNotificationCenter *)center
       didActivateNotification:(NSUserNotification *)notification {
    [self openPage:notification];
    [NSApp terminate:nil];
}
- (void)applicationDidFinishLaunching:(NSNotification *)event {
    NSArray *args = NSProcessInfo.processInfo.arguments;
    NSUserNotification *clicked = event.userInfo[NSApplicationLaunchUserNotificationKey];
    if (clicked || args.count != 4) {
        [self openPage:clicked];
        [NSApp terminate:nil];
        return;
    }
    NSUserNotificationCenter *center = NSUserNotificationCenter.defaultUserNotificationCenter;
    center.delegate = self;
    NSUserNotification *note = [NSUserNotification new];
    note.title = args[1];
    note.informativeText = args[2];
    note.userInfo = @{@"day":args[3]};
    note.identifier = NSUUID.UUID.UUIDString;
    [center deliverNotification:note];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        BOOL delivered = NO;
        for (NSUserNotification *item in center.deliveredNotifications)
            if ([item.identifier isEqualToString:note.identifier]) delivered = YES;
        exit(delivered ? 0 : 2);
    });
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        JWDelegate *delegate = [JWDelegate new];
        app.delegate = delegate;
        [app run];
    }
    return 0;
}
