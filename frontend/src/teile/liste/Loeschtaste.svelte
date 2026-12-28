<script lang="ts">
  // Papierkorb zum Halten; was dabei weggeht, steht in der Erklärung
  import { HaltenTaste } from "appkern-oberflaeche";

  let { folge, text = "", klasse = "", tun }: { folge: string; text?: string; klasse?: string; tun: () => unknown } = $props();
</script>

<span class="vl-loeschen" role="none" onclick={(e) => e.stopPropagation()}>
  <HaltenTaste klasse="wh-taste {text ? '' : 'quadrat'} {klasse}" titel="1 Sekunde halten: {folge}" onausgeloest={tun}><i class="fa-solid fa-trash"></i>{#if text}<span>{text}</span>{/if}</HaltenTaste>
</span>
