// This entrypoint is bundled from stdin in frontend/. The app's mutation
// listener is connected directly, with the event stream intentionally absent.
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import MemoryPanel from "./src/MemoryPanel";
import { createQueryClient, mutationKeys, invalidateFresh } from "./src/queryClient";
import { onApiMutation } from "./src/api";

const client = createQueryClient();
onApiMutation((path, owner) =>
  Promise.all(mutationKeys(path, owner, client).map(key => invalidateFresh(client, key))));
const scope = window.reviewScope;
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <MemoryPanel token={crypto.randomUUID()} sites={[{id:scope, name:"Local observation"}]}/>
  </QueryClientProvider>
);
