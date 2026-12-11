<script lang="ts">
  let { label }: { label: string } = $props()
</script>

<div class="mx-auto mt-24 max-w-md rounded-xl border border-border bg-surface px-8 py-10 text-center">
  <h2 class="text-[17px] font-semibold">{label}</h2>
  <p class="mt-2 text-[13.5px] text-muted">
    Esta sección se está pasando a la nueva versión. La 0.9.3 no se publicará hasta que esté completa.
  </p>
</div>
