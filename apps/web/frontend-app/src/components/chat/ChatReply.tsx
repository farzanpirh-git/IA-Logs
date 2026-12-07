import Markdown from "react-markdown";
import type { ChatMessage } from "@/types/chat.dto";

export default function ChatReply({ message }: { message: ChatMessage }) {
  return <>
    <div className="[&_p]:my-2 [&_strong]:font-bold [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-5 [&_ol]:pl-5 [&_li]:my-1 [&_pre]:my-2 [&_pre]:overflow-auto [&_pre]:rounded [&_pre]:bg-white [&_pre]:p-3 [&_code]:font-mono [&_code]:text-sm [&_a]:text-brand [&_a]:underline">
      <Markdown skipHtml disallowedElements={["img"]}>{message.content}</Markdown>
    </div>
    {message.generation?.truncated && <p role="alert" className="my-2 font-semibold text-[#9d2146]">Reply cut short: the generation limit was reached. Ask for a shorter answer or ask the assistant to continue.</p>}
    {message.generation && <details className="mt-2 text-xs text-muted">
      <summary>Generation details</summary>
      Finish reason: {message.generation.finishReason ?? "unavailable"}
      {" · "}Prompt tokens: {message.generation.usage?.promptTokens ?? "unavailable"}
      {" · "}Reply tokens: {message.generation.usage?.completionTokens ?? "unavailable"}
      {" · "}Reply budget: {message.generation.requestedMaxTokens}
      {" · "}Context: {message.generation.contextTokens}
    </details>}
  </>;
}
