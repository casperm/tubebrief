//
// apple_speech_transcribe.m
// Fast, 100% on-device macOS Speech.framework audio transcriber.
// Compiles with:
//   clang -O2 -fobjc-arc -framework Foundation -framework AVFoundation -framework Speech apple_speech_transcribe.m -o apple_speech_transcribe
//

#import <Foundation/Foundation.h>
#import <AVFoundation/AVFoundation.h>
#import <Speech/Speech.h>

static NSString *FormatTimestamp(double seconds) {
    if (seconds < 0) seconds = 0;
    int totalSec = (int)floor(seconds);
    int hrs = totalSec / 3600;
    int mins = (totalSec % 3600) / 60;
    int secs = totalSec % 60;
    if (hrs > 0) {
        return [NSString stringWithFormat:@"%02d:%02d:%02d", hrs, mins, secs];
    } else {
        return [NSString stringWithFormat:@"%02d:%02d", mins, secs];
    }
}

int main(int argc, const char * argv[]) {
    @autoreleasepool {
        NSArray<NSString *> *args = [[NSProcessInfo processInfo] arguments];
        if (args.count < 2) {
            fprintf(stderr, "Usage: %s <audio_file> [--locale en-US] [--window 300] [--context \"term1,term2\"] [--output out.json]\n", argv[0]);
            return 1;
        }

        NSString *audioPath = args[1];
        NSString *localeId = @"en-US";
        double windowSec = 300.0;
        double startOffsetSec = 0.0;
        double maxDurationSec = -1.0;
        NSString *contextArg = @"";
        NSString *outputPath = nil;

        for (NSUInteger i = 2; i < args.count; i++) {
            NSString *arg = args[i];
            if ([arg isEqualToString:@"--locale"] && i + 1 < args.count) {
                localeId = args[++i];
            } else if ([arg isEqualToString:@"--window"] && i + 1 < args.count) {
                windowSec = [args[++i] doubleValue];
                if (windowSec < 30.0) windowSec = 30.0;
            } else if ([arg isEqualToString:@"--start"] && i + 1 < args.count) {
                startOffsetSec = MAX(0.0, [args[++i] doubleValue]);
            } else if ([arg isEqualToString:@"--duration"] && i + 1 < args.count) {
                maxDurationSec = [args[++i] doubleValue];
            } else if ([arg isEqualToString:@"--context"] && i + 1 < args.count) {
                contextArg = args[++i];
            } else if ([arg isEqualToString:@"--output"] && i + 1 < args.count) {
                outputPath = args[++i];
            }
        }

        NSError *err = nil;
        NSURL *url = [NSURL fileURLWithPath:audioPath];
        AVAudioFile *audioFile = [[AVAudioFile alloc] initForReading:url error:&err];
        if (!audioFile) {
            fprintf(stderr, "Error opening audio file '%s': %s\n", [audioPath UTF8String], [[err localizedDescription] UTF8String]);
            return 1;
        }

        double sampleRate = audioFile.processingFormat.sampleRate;
        AVAudioFramePosition totalFrames = audioFile.length;
        double totalDuration = (double)totalFrames / sampleRate;

        fprintf(stderr, "[apple_speech_transcribe] File: %s\n", [audioPath UTF8String]);
        fprintf(stderr, "[apple_speech_transcribe] Duration: %.2fs (%s), Sample Rate: %.0f Hz, Locale: %s\n",
                totalDuration, [FormatTimestamp(totalDuration) UTF8String], sampleRate, [localeId UTF8String]);

        SFSpeechRecognizer *recognizer = [[SFSpeechRecognizer alloc] initWithLocale:[NSLocale localeWithLocaleIdentifier:localeId]];
        if (!recognizer || !recognizer.isAvailable) {
            fprintf(stderr, "Error: SFSpeechRecognizer not available for locale %s\n", [localeId UTF8String]);
            return 1;
        }

        NSMutableArray<NSString *> *contextualStrings = [NSMutableArray array];
        if (contextArg.length > 0) {
            for (NSString *part in [contextArg componentsSeparatedByString:@","]) {
                NSString *trimmed = [part stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if (trimmed.length > 0) {
                    [contextualStrings addObject:trimmed];
                }
            }
        }

        NSMutableArray<NSDictionary *> *allSegments = [NSMutableArray array];
        AVAudioFramePosition currentFrame = (AVAudioFramePosition)(startOffsetSec * sampleRate);
        AVAudioFramePosition endFrame = totalFrames;
        if (maxDurationSec > 0.0) {
            AVAudioFramePosition targetEnd = currentFrame + (AVAudioFramePosition)(maxDurationSec * sampleRate);
            if (targetEnd < endFrame) endFrame = targetEnd;
        }
        int windowIdx = 0;

        while (currentFrame < endFrame) {
            @autoreleasepool {
                windowIdx++;
                double windowStartSec = (double)currentFrame / sampleRate;
                AVAudioFramePosition remainingFrames = endFrame - currentFrame;
                AVAudioFrameCount framesToRead = (AVAudioFrameCount)MIN((double)remainingFrames, windowSec * sampleRate);
                double windowEndSec = windowStartSec + ((double)framesToRead / sampleRate);

                fprintf(stderr, "[apple_speech_transcribe] Window %d: %s -> %s (%.1fs)...\n",
                        windowIdx, [FormatTimestamp(windowStartSec) UTF8String], [FormatTimestamp(windowEndSec) UTF8String],
                        (double)framesToRead / sampleRate);

                audioFile.framePosition = currentFrame;
                AVAudioPCMBuffer *buffer = [[AVAudioPCMBuffer alloc] initWithPCMFormat:audioFile.processingFormat frameCapacity:framesToRead];
                if (![audioFile readIntoBuffer:buffer frameCount:framesToRead error:&err]) {
                    fprintf(stderr, "Warning: failed reading frame at %.1fs: %s\n", windowStartSec, [[err localizedDescription] UTF8String]);
                    break;
                }

                SFSpeechAudioBufferRecognitionRequest *req = [[SFSpeechAudioBufferRecognitionRequest alloc] init];
                if (recognizer.supportsOnDeviceRecognition) {
                    req.requiresOnDeviceRecognition = YES;
                }
                req.addsPunctuation = YES;
                req.shouldReportPartialResults = YES;
                if (contextualStrings.count > 0) {
                    req.contextualStrings = contextualStrings;
                }

                [req appendAudioPCMBuffer:buffer];
                [req endAudio];

                __block BOOL windowDone = NO;
                __block double lastEmittedEndRel = 0.0;
                __block NSString *lastPartialText = @"";

                SFSpeechRecognitionTask *task = [recognizer recognitionTaskWithRequest:req resultHandler:^(SFSpeechRecognitionResult * _Nullable result, NSError * _Nullable error) {
                    if (result) {
                        NSString *text = [result.bestTranscription.formattedString stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                        if (text.length > 0) {
                            lastPartialText = text;
                        }
                        SFTranscriptionSegment *firstSeg = result.bestTranscription.segments.firstObject;
                        SFTranscriptionSegment *lastSeg = result.bestTranscription.segments.lastObject;
                        double relStart = firstSeg ? firstSeg.timestamp : 0.0;
                        double relEnd = lastSeg ? (lastSeg.timestamp + lastSeg.duration) : 0.0;

                        if (relEnd > 0.0 || result.isFinal) {
                            if (relEnd <= 0.0) {
                                relStart = lastEmittedEndRel;
                                relEnd = (double)framesToRead / sampleRate;
                            }
                            if (text.length > 0) {
                                double absStart = windowStartSec + relStart;
                                double absEnd = windowStartSec + relEnd;
                                NSDictionary *prev = allSegments.lastObject;
                                BOOL isDuplicate = NO;
                                if (prev) {
                                    double prevStart = [prev[@"start"] doubleValue];
                                    NSString *prevText = prev[@"text"];
                                    if (fabs(prevStart - absStart) < 0.8 || [prevText isEqualToString:text]) {
                                        isDuplicate = YES;
                                    }
                                }
                                NSDictionary *segDict = @{
                                    @"index": @(isDuplicate ? [prev[@"index"] intValue] : (int)allSegments.count + 1),
                                    @"start": @(round(absStart * 100.0) / 100.0),
                                    @"end": @(round(absEnd * 100.0) / 100.0),
                                    @"start_formatted": FormatTimestamp(absStart),
                                    @"end_formatted": FormatTimestamp(absEnd),
                                    @"text": text
                                };
                                if (isDuplicate) {
                                    [allSegments replaceObjectAtIndex:allSegments.count - 1 withObject:segDict];
                                } else {
                                    [allSegments addObject:segDict];
                                    fprintf(stderr, "  [%s - %s] %s\n",
                                            [FormatTimestamp(absStart) UTF8String],
                                            [FormatTimestamp(absEnd) UTF8String],
                                            [[text substringToIndex:MIN((NSUInteger)80, text.length)] UTF8String]);
                                }
                                lastEmittedEndRel = relEnd;
                            }
                        }
                        if (result.isFinal) {
                            windowDone = YES;
                        }
                    }
                    if (error) {
                        if (lastPartialText.length > 0) {
                            NSDictionary *prev = allSegments.lastObject;
                            if (!prev || ![prev[@"text"] isEqualToString:lastPartialText]) {
                                double absStart = windowStartSec + lastEmittedEndRel;
                                double absEnd = windowEndSec;
                                [allSegments addObject:@{
                                    @"index": @((int)allSegments.count + 1),
                                    @"start": @(round(absStart * 100.0) / 100.0),
                                    @"end": @(round(absEnd * 100.0) / 100.0),
                                    @"start_formatted": FormatTimestamp(absStart),
                                    @"end_formatted": FormatTimestamp(absEnd),
                                    @"text": lastPartialText
                                }];
                            }
                        }
                        windowDone = YES;
                    }
                }];

                NSDate *timeout = [NSDate dateWithTimeIntervalSinceNow:MAX(60.0, windowSec * 0.8)];
                while (!windowDone && [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.05]]) {
                    if ([[NSDate date] compare:timeout] == NSOrderedDescending) {
                        fprintf(stderr, "Warning: window %d timed out\n", windowIdx);
                        [task cancel];
                        break;
                    }
                }
                currentFrame += framesToRead;
            }
        }

        NSMutableArray<NSString *> *fullTextParts = [NSMutableArray arrayWithCapacity:allSegments.count];
        for (NSDictionary *seg in allSegments) {
            [fullTextParts addObject:seg[@"text"]];
        }

        NSDictionary *outputObj = @{
            @"audio_path": audioPath,
            @"locale": localeId,
            @"duration_seconds": @(round(totalDuration * 100.0) / 100.0),
            @"duration_formatted": FormatTimestamp(totalDuration),
            @"sample_rate": @(sampleRate),
            @"segment_count": @(allSegments.count),
            @"segments": allSegments,
            @"full_text": [fullTextParts componentsJoinedByString:@" "]
        };

        NSData *jsonData = [NSJSONSerialization dataWithJSONObject:outputObj options:NSJSONWritingPrettyPrinted error:&err];
        if (!jsonData) {
            fprintf(stderr, "Error serializing JSON: %s\n", [[err localizedDescription] UTF8String]);
            return 1;
        }

        if (outputPath) {
            if (![jsonData writeToFile:outputPath options:NSDataWritingAtomic error:&err]) {
                fprintf(stderr, "Error writing JSON to %s: %s\n", [outputPath UTF8String], [[err localizedDescription] UTF8String]);
                return 1;
            }
            fprintf(stderr, "[apple_speech_transcribe] Saved %lu segments to %s\n", (unsigned long)allSegments.count, [outputPath UTF8String]);
        } else {
            NSString *jsonStr = [[NSString alloc] initWithData:jsonData encoding:NSUTF8StringEncoding];
            printf("%s\n", [jsonStr UTF8String]);
        }
    }
    return 0;
}
