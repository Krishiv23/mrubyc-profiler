# Host-only trace of the actual Ruby stages, with a cooperative Fiber scheduler.
# Each input and output is checked at the handoff, before checksum reduction.
class Task
  def self.pass
    Fiber.yield
  end
end

root = File.expand_path("../../../benchmarks/environment_v1", __dir__)
normal = Array.new(32) { |i| 190 + (i * 17 + 5) % 61 }
edge = [221,222,223,222,222,222,222,222,220,219,218,217,216,215,214,213,
        214,215,216,217,218,219,220,221,222,223,224,225,226,227,228,229]
routines = %w[acquire filter alarm telemetry supervise]
[normal, edge].each do |samples|
  %w[fresh ring].each do |variant|
    $phase = $sample = $filtered = $alarm = $packet = nil
    $fixture_samples = samples
    fibers = routines.map do |name|
      filepath = File.join(root, "#{name == 'filter' ? "filter_#{variant}" : name}.rb")
      source = File.read(filepath)
      if name == "acquire" && samples.equal?(edge)
        literal = "190 + (i * 17 + 5) % 61"
        raise "input fixture substitution drift" unless source.scan(literal).length == 1
        source = source.sub(literal, "$fixture_samples.fetch(i)")
      end
      Fiber.new { eval(source, binding, filepath) }
    end
    input_digest = filter_digest = alarm_digest = packet_sum = trace_digest = 0
    packets = 0
    samples.each_with_index do |sample, i|
      window = samples[[i-3, 0].max..i]
      average = window.sum.div(window.length)
      alarm = average < 222 ? 0 : 1
      packet = (i+1).divmod(4).last.zero? ? (i+1)*1024+average*2+alarm : 0

      fibers[0].resume
      raise "sample #{i}" unless $phase == 1 && $sample == sample
      # Producer must yield without overwriting an occupied mailbox.
      fibers[0].resume if i < samples.length - 1
      raise "overwrite #{i}" unless $phase == 1 && $sample == sample
      fibers[1].resume
      raise "average #{i}" unless $phase == 2 && $filtered == average
      fibers[2].resume
      raise "alarm #{i}" unless $phase == 3 && $alarm == alarm
      prior_packet = $packet
      fibers[3].resume
      raise "telemetry #{i}" unless $phase == 4 && $packet == (packet.zero? ? prior_packet : packet)
      fibers[4].resume
      raise "mailbox not released #{i}" unless $phase == 0

      input_digest += (i+1)*sample
      filter_digest += (i+1)*average
      alarm_digest += (i+1)*alarm
      packet_sum += packet
      packets += 1 unless packet.zero?
      trace_digest = (31*trace_digest+sample+3*average+7*alarm+packet) % 1000003
    end
    fibers.each { |fiber| fiber.resume if fiber.alive? }
    raise "lifetime incomplete" if fibers.any?(&:alive?)
    raise "batch count" unless packets == 8
    raise "summary outputs" unless [$arith_result,$branch_result,$score_result,$yield_result,$priority_result] ==
      [input_digest,filter_digest,alarm_digest,packet_sum,trace_digest]
    puts "#{variant} #{samples.equal?(normal) ? 'native-input' : 'edge-input'} 32 samples, 8 packets, 5 completions"
  end
end
