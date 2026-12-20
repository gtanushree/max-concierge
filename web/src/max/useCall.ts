import type { Room } from "livekit-client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, type CallPass, type Language, type TurnEvent, startCall } from "../lib/api";

export type CallState = "off" | "connecting" | "listening" | "thinking" | "speaking";

const TURN_TOPIC = "max.turn"; // what the voice worker sends this page
const CHAT_TOPIC = "lk.chat"; // typed messages during a call
const JOIN_TIMEOUT_MS = 15_000;

type Handlers = { onEvent: (event: TurnEvent) => void; onJoined: (pass: CallPass) => void };

/** One voice call with Max: the microphone, his voice and his state. */
export function useCall({ onEvent, onJoined }: Handlers) {
  const [state, setState] = useState<CallState>("off");
  const [muted, setMuted] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const room = useRef<Room | null>(null);
  const attempt = useRef(0); // goes up when a call starts or ends, so a call ended while connecting stays ended

  const end = useCallback(() => {
    attempt.current += 1;
    void room.current?.disconnect();
    room.current = null;
    setState("off");
  }, []);

  useEffect(() => end, [end]);

  const start = async (conversationId: string | null, language: Language | null) => {
    const mine = ++attempt.current;
    const current = () => attempt.current === mine;
    setProblem(null);
    setMuted(false);
    setState("connecting");
    try {
      await connect(conversationId, language, current);
    } catch (error) {
      if (!current()) return;
      const blocked = error instanceof DOMException && error.name === "NotAllowedError";
      setProblem(
        blocked
          ? "The browser blocked the microphone. Allow it in the address bar, or type instead."
          : (error instanceof ApiError && error.detail) || "The call couldn't start. You can still type.",
      );
      end();
    }
  };

  const connect = async (conversationId: string | null, language: Language | null, current: () => boolean) => {
    // Loaded only when someone calls: most visits are typed, and this is most of the page's weight.
    const { Room, RoomEvent, Track } = await import("livekit-client");
    if (!current()) return;
    const call = new Room();
    room.current = call;

    call.registerTextStreamHandler(TURN_TOPIC, async (reader) => {
      const event = JSON.parse(await reader.readAll()) as TurnEvent;
      if (current()) onEvent(event);
    });
    call.on(RoomEvent.TrackSubscribed, (track) => {
      if (track.kind === Track.Kind.Audio) document.body.append(track.attach());
    });
    call.on(RoomEvent.TrackUnsubscribed, (track) => track.detach().forEach((element) => element.remove()));
    call.on(RoomEvent.ParticipantAttributesChanged, (changed, participant) => {
      const agentState = changed["lk.agent.state"];
      if (!participant.isAgent || !current()) return;
      if (agentState === "listening" || agentState === "thinking" || agentState === "speaking") setState(agentState);
    });
    call.on(RoomEvent.Disconnected, () => {
      if (current()) end();
    });

    const pass = await startCall(conversationId, language);
    if (!current()) return;
    onJoined(pass);
    await call.connect(pass.server_url, pass.token);
    if (current()) await call.localParticipant.setMicrophoneEnabled(true);
    if (!current()) return void call.disconnect(); // ended while connecting: this also turns the microphone off
    window.setTimeout(() => {
      if (current() && ![...call.remoteParticipants.values()].some((p) => p.isAgent)) {
        setProblem("Max didn't pick up. Try again, or type instead.");
        end();
      }
    }, JOIN_TIMEOUT_MS);
  };

  const toggleMute = async () => {
    await room.current?.localParticipant.setMicrophoneEnabled(muted);
    setMuted(!muted);
  };

  const type = (text: string) => room.current?.localParticipant.sendText(text, { topic: CHAT_TOPIC });

  return { state, muted, problem, start, end, toggleMute, type };
}
