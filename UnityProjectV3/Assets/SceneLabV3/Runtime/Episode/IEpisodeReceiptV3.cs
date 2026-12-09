// A component that adds one object to episode_receipt.json under its own key (the calibration reach
// program records, per condition, what was commanded and what was achieved).

using SceneLab.V2.Json;

namespace SceneLab.V3.Episode
{
    public interface IEpisodeReceiptV3
    {
        string ReceiptKey { get; }

        JsonValue ReceiptValue();
    }
}
